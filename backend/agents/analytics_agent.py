"""
agents/analytics_agent.py
--------------------------
WHY THIS FILE EXISTS:
  This is the core of the entire project — a LangGraph stateful agent
  that converts a plain English question into a complete analytics report.

  LangGraph is a framework for building stateful, multi-step AI agents.
  Instead of one big prompt, the agent moves through a GRAPH of specialized nodes,
  where each node does one thing well.

GRAPH ARCHITECTURE:
  ┌─────────────────────────────────────────────────────────┐
  │                   AgentState (shared memory)            │
  └─────────────────────────────────────────────────────────┘
         │
         ▼
  [schema_inspector]    Reads DB schema → injects into state
         │
         ▼
  [sql_writer]          Uses schema + question → writes SQL
         │
         ▼
  [sql_executor]        Runs SQL → gets data rows
         │
    ┌────┴────┐
    │         │
    ▼         ▼
 (success) (error: retry)
    │
    ▼
  [chart_recommender]   Picks best visualization for the data
         │
         ▼
  [narrative_writer]    Writes plain English answer
         │
         ▼
  [END]

WHY LANGGRAPH OVER JUST CHAINING PROMPTS?
  1. STATE: Each node reads/writes to a shared AgentState TypedDict.
     You always know what's in the agent's "memory" at each step.
  2. BRANCHING: After sql_executor, we branch based on success/failure.
     If SQL fails, we retry with error context (the AI sees its own mistake).
  3. RETRIES: The retry loop is explicit in the graph, not hidden.
     You can inspect state["retry_count"] at any time.
  4. TRACING: Every node visit is logged to agent_trace in state.
     This produces the step-by-step trace shown in the UI.

SQL RETRY STRATEGY:
  If the SQL executor returns an error, the agent loops back to sql_writer.
  The error is injected into the prompt: "Your previous SQL had this error: [error].
  Please fix it." This self-correction catches most SQL syntax errors in 1-2 retries.
  Max retries = 3 before giving up.
"""

import anthropic
import os
import time
import json
from typing import TypedDict, Optional, Annotated
from langgraph.graph import StateGraph, END
from services.sql_executor import SQLExecutor, QueryResult
from services.chart_recommender import recommend_chart
import logging

logger = logging.getLogger(__name__)

MODEL = "claude-3-5-sonnet-20241022"
MAX_SQL_RETRIES = 3


# ── Agent State ───────────────────────────────────────────────────────────────

class AgentState(TypedDict):
    """
    Shared state passed between all nodes.
    Every node reads from this dict and writes back to it.
    This is LangGraph's central "working memory" for one analysis run.
    """
    # Inputs (set before graph starts)
    question: str
    conn_string: str
    conversation_history: list[dict]  # previous Q&A for context

    # Populated by schema_inspector
    schema: str

    # Populated by sql_writer
    sql: str

    # Populated by sql_executor
    query_result: Optional[dict]       # serialized QueryResult
    sql_error: Optional[str]
    retry_count: int

    # Populated by chart_recommender
    chart_config: Optional[dict]

    # Populated by narrative_writer
    narrative: str

    # Meta: trace for the UI
    agent_trace: list[dict]            # [{node, duration_ms, summary}]
    status: str                        # running | done | error


# ── Node Implementations ──────────────────────────────────────────────────────

def schema_inspector_node(state: AgentState) -> AgentState:
    """
    NODE: schema_inspector
    ----------------------
    Connects to the target database and retrieves its full schema.
    This schema is injected into all subsequent prompts so the AI
    knows exactly what tables and columns exist — preventing hallucination.
    """
    start = time.time()

    executor = SQLExecutor(state["conn_string"])
    schema = executor.get_schema()
    executor.close()

    duration = int((time.time() - start) * 1000)
    trace_entry = {
        "node": "schema_inspector",
        "duration_ms": duration,
        "summary": f"Retrieved schema: {len(schema.splitlines())} tables/views"
    }

    return {
        **state,
        "schema": schema,
        "agent_trace": state.get("agent_trace", []) + [trace_entry]
    }


def sql_writer_node(state: AgentState) -> AgentState:
    """
    NODE: sql_writer
    ----------------
    Uses Claude to write a PostgreSQL query answering the user's question.
    Has access to:
      - The full DB schema (prevents hallucinated column names)
      - The user's question
      - Previous SQL errors (if this is a retry — enables self-correction)
      - Conversation history (for follow-up questions)

    Uses tool-calling to ensure structured output — SQL always returned
    in the `sql` field, never buried in free text.
    """
    start = time.time()
    client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

    retry_context = ""
    if state.get("sql_error") and state.get("retry_count", 0) > 0:
        retry_context = f"""
Your previous SQL query failed with this error:
```
{state['sql_error']}
```
Previous SQL that failed:
```sql
{state.get('sql', '')}
```
Please fix the error and write a corrected query.
"""

    # Build conversation context for follow-up questions
    history_context = ""
    if state.get("conversation_history"):
        history_context = "\nPrevious questions in this conversation:\n"
        for turn in state["conversation_history"][-3:]:  # last 3 turns
            history_context += f"Q: {turn['question']}\nSQL used: {turn.get('sql', 'N/A')}\n\n"

    system = f"""You are an expert PostgreSQL data analyst.
Write precise, efficient SQL queries to answer business questions.

DATABASE SCHEMA:
{state['schema']}

RULES:
- Only write SELECT queries (no INSERT/UPDATE/DELETE)
- Use exact column names from the schema above
- Use DATE_TRUNC for time-based groupings
- Add ORDER BY for time series queries
- Avoid SELECT * — only select columns relevant to the question
- For trend queries, always include a date column
- Use meaningful column aliases (e.g., AS total_revenue, not AS col1)
- Never add a LIMIT clause — the system handles that automatically
{history_context}"""

    user_message = f"""{retry_context}Question: {state['question']}

Write a SQL query to answer this question. Use the write_sql tool."""

    tool = {
        "name": "write_sql",
        "description": "Write a PostgreSQL SELECT query to answer the business question",
        "input_schema": {
            "type": "object",
            "properties": {
                "sql": {
                    "type": "string",
                    "description": "The complete PostgreSQL SELECT query"
                },
                "explanation": {
                    "type": "string",
                    "description": "Brief explanation of the query logic (1-2 sentences)"
                }
            },
            "required": ["sql", "explanation"]
        }
    }

    response = client.messages.create(
        model=MODEL,
        max_tokens=1000,
        system=system,
        tools=[tool],
        tool_choice={"type": "tool", "name": "write_sql"},
        messages=[{"role": "user", "content": user_message}]
    )

    sql = ""
    explanation = ""
    for block in response.content:
        if block.type == "tool_use":
            sql = block.input.get("sql", "")
            explanation = block.input.get("explanation", "")

    duration = int((time.time() - start) * 1000)
    trace_entry = {
        "node": "sql_writer",
        "duration_ms": duration,
        "summary": explanation or "SQL query generated",
        "output": sql
    }

    return {
        **state,
        "sql": sql,
        "sql_error": None,  # clear previous error
        "agent_trace": state.get("agent_trace", []) + [trace_entry]
    }


def sql_executor_node(state: AgentState) -> AgentState:
    """
    NODE: sql_executor
    ------------------
    Executes the SQL query against the target database.
    Returns the data rows as JSON-serializable dicts.
    If execution fails, stores the error for the retry loop.
    """
    start = time.time()
    executor = SQLExecutor(state["conn_string"])
    result = executor.execute(state["sql"])
    executor.close()

    duration = int((time.time() - start) * 1000)

    if result.success:
        trace_entry = {
            "node": "sql_executor",
            "duration_ms": duration,
            "summary": f"Query executed — {result.row_count} rows returned"
        }
        return {
            **state,
            "query_result": {
                "rows": result.rows,
                "columns": result.columns,
                "row_count": result.row_count,
                "sql_executed": result.sql_executed
            },
            "sql_error": None,
            "agent_trace": state.get("agent_trace", []) + [trace_entry]
        }
    else:
        trace_entry = {
            "node": "sql_executor",
            "duration_ms": duration,
            "summary": f"SQL error: {result.error}",
            "error": result.error
        }
        return {
            **state,
            "query_result": None,
            "sql_error": result.error,
            "retry_count": state.get("retry_count", 0) + 1,
            "agent_trace": state.get("agent_trace", []) + [trace_entry]
        }


def should_retry(state: AgentState) -> str:
    """
    CONDITIONAL EDGE: decides whether to retry SQL writing or proceed.
    LangGraph routing function — returns the name of the next node.

    If SQL failed and we haven't hit max retries → loop back to sql_writer
    Otherwise → proceed to chart_recommender (even with empty data)
    """
    if state.get("sql_error") and state.get("retry_count", 0) < MAX_SQL_RETRIES:
        logger.info(f"SQL failed, retrying (attempt {state['retry_count']}/{MAX_SQL_RETRIES})")
        return "sql_writer"
    return "chart_recommender"


def chart_recommender_node(state: AgentState) -> AgentState:
    """
    NODE: chart_recommender
    -----------------------
    Picks the best chart type for the query result.
    Uses heuristics (fast, no API call) defined in services/chart_recommender.py.
    Falls back to table view if data is ambiguous.
    """
    start = time.time()

    chart_config = {"type": "table", "title": "Results"}
    if state.get("query_result") and state["query_result"]["rows"]:
        from services.sql_executor import QueryResult as QR
        qr = QR(
            success=True,
            rows=state["query_result"]["rows"],
            columns=state["query_result"]["columns"],
            row_count=state["query_result"]["row_count"]
        )
        chart_config = recommend_chart(qr, state["question"])

    duration = int((time.time() - start) * 1000)
    trace_entry = {
        "node": "chart_recommender",
        "duration_ms": duration,
        "summary": f"Chart type: {chart_config['type']}",
        "output": chart_config
    }

    return {
        **state,
        "chart_config": chart_config,
        "agent_trace": state.get("agent_trace", []) + [trace_entry]
    }


def narrative_writer_node(state: AgentState) -> AgentState:
    """
    NODE: narrative_writer
    ----------------------
    Final node. Uses Claude to write a plain-English answer to the user's question,
    grounded in the actual data that was returned.

    This is NOT a summary of the SQL — it's a business-meaningful answer.
    "Revenue grew 23% over Q4, driven by enterprise plan expansion" not
    "The query returned 12 rows with columns month and total_mrr."
    """
    start = time.time()
    client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

    # Build data summary for the prompt
    data_context = ""
    if state.get("query_result") and state["query_result"]["rows"]:
        rows = state["query_result"]["rows"]
        cols = state["query_result"]["columns"]
        row_count = state["query_result"]["row_count"]

        # Show first 20 rows as context
        data_preview = json.dumps(rows[:20], indent=2, default=str)
        data_context = f"""
Query returned {row_count} rows with columns: {', '.join(cols)}

Data (first 20 rows):
{data_preview}
"""
    elif state.get("sql_error"):
        data_context = f"The query failed after {MAX_SQL_RETRIES} attempts. Error: {state['sql_error']}"

    system = """You are an expert data analyst presenting findings to a business audience.
Write clear, insightful analysis grounded in the actual data.

RULES:
- Be specific — cite actual numbers from the data
- Highlight the most important insight first
- Note any trends, anomalies, or patterns
- Keep it concise (3-5 sentences for simple questions, up to 8 for complex ones)
- Write in plain English, no SQL or technical jargon
- If the query failed, explain what went wrong in plain terms and suggest rephrasing"""

    user_message = f"""Question: {state['question']}

SQL Query Used:
```sql
{state.get('sql', 'N/A')}
```
{data_context}

Write a clear, insightful answer to the question based on this data."""

    response = client.messages.create(
        model=MODEL,
        max_tokens=500,
        system=system,
        messages=[{"role": "user", "content": user_message}]
    )

    narrative = response.content[0].text.strip()
    duration = int((time.time() - start) * 1000)
    trace_entry = {
        "node": "narrative_writer",
        "duration_ms": duration,
        "summary": "Narrative answer generated"
    }

    return {
        **state,
        "narrative": narrative,
        "status": "done",
        "agent_trace": state.get("agent_trace", []) + [trace_entry]
    }


# ── Graph Assembly ─────────────────────────────────────────────────────────────

def build_analytics_graph() -> StateGraph:
    """
    Builds and compiles the LangGraph analytics agent.

    The graph is compiled once at startup and reused for all queries.
    Compilation validates the graph structure and optimizes execution.

    Returns the compiled graph ready to be invoked with initial state.
    """
    graph = StateGraph(AgentState)

    # Add all nodes
    graph.add_node("schema_inspector",  schema_inspector_node)
    graph.add_node("sql_writer",        sql_writer_node)
    graph.add_node("sql_executor",      sql_executor_node)
    graph.add_node("chart_recommender", chart_recommender_node)
    graph.add_node("narrative_writer",  narrative_writer_node)

    # Define edges (flow between nodes)
    graph.set_entry_point("schema_inspector")
    graph.add_edge("schema_inspector", "sql_writer")
    graph.add_edge("sql_writer",       "sql_executor")

    # Conditional edge: retry on SQL error, or proceed to chart
    graph.add_conditional_edges(
        "sql_executor",
        should_retry,
        {
            "sql_writer":        "sql_writer",       # retry path
            "chart_recommender": "chart_recommender" # success path
        }
    )

    graph.add_edge("chart_recommender", "narrative_writer")
    graph.add_edge("narrative_writer",  END)

    return graph.compile()


# Global compiled graph — built once at import time
analytics_graph = build_analytics_graph()


# ── Public Interface ──────────────────────────────────────────────────────────

def run_analysis(
    question: str,
    conn_string: str,
    conversation_history: list[dict] = None
) -> dict:
    """
    Main entry point. Runs the full agent pipeline for one question.

    Args:
        question: Natural language business question
        conn_string: Target database connection string
        conversation_history: Previous Q&A turns for context-aware follow-ups

    Returns:
        Complete agent state after all nodes have run.
    """
    initial_state: AgentState = {
        "question": question,
        "conn_string": conn_string,
        "conversation_history": conversation_history or [],
        "schema": "",
        "sql": "",
        "query_result": None,
        "sql_error": None,
        "retry_count": 0,
        "chart_config": None,
        "narrative": "",
        "agent_trace": [],
        "status": "running"
    }

    final_state = analytics_graph.invoke(initial_state)
    return final_state
