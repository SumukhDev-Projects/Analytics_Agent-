"""
main.py
-------
FastAPI application. All routes defined here.

ROUTE GROUPS:
  /sources        — manage data source connections
  /conversations  — create and retrieve chat sessions
  /ask            — ask a question (triggers LangGraph agent)
  /results        — retrieve analysis results
  /stats          — dashboard stats

KEY PATTERN: ask endpoint
  POST /ask → creates AnalysisResult record (status=pending) → runs agent in background
  GET /results/{id} → poll until status=done

WHY BACKGROUND TASKS?
  The full agent pipeline (schema → SQL → execute → chart → narrative) takes 10-20 seconds.
  If we ran it synchronously, the HTTP connection would time out.
  Background tasks let us return immediately with a result_id, then poll.
"""

from fastapi import FastAPI, Depends, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from sqlalchemy import func
import uuid
from datetime import datetime
import time

from database.db import (
    get_db, create_tables,
    DataSource, Conversation, AnalysisResult
)
from models.schemas import (
    DataSourceCreate, DataSourceResponse,
    ConversationCreate, ConversationResponse,
    QuestionRequest, AnalysisResultResponse,
    DashboardStats
)
from services.sql_executor import SQLExecutor
from agents.analytics_agent import run_analysis

app = FastAPI(
    title="Autonomous Analytics Agent",
    description="Ask questions about your data in plain English",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def startup():
    create_tables()


@app.get("/health")
def health():
    return {"status": "ok", "service": "analytics-agent"}


# ── Data Sources ──────────────────────────────────────────────────────────────

@app.post("/sources", response_model=DataSourceResponse)
def create_source(data: DataSourceCreate, db: Session = Depends(get_db)):
    """Save a data source. Tests connection before saving."""
    try:
        executor = SQLExecutor(data.conn_string)
        schema = executor.get_schema()
        executor.close()
        if not schema or schema == "Schema unavailable":
            raise ValueError("Could not read schema — check connection string")
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Connection failed: {str(e)}")

    source = DataSource(
        id=str(uuid.uuid4()),
        name=data.name,
        description=data.description,
        conn_string=data.conn_string
    )
    db.add(source)
    db.commit()
    db.refresh(source)
    return source


@app.get("/sources", response_model=list[DataSourceResponse])
def list_sources(db: Session = Depends(get_db)):
    return db.query(DataSource).order_by(DataSource.created_at.desc()).all()


@app.delete("/sources/{source_id}")
def delete_source(source_id: str, db: Session = Depends(get_db)):
    source = db.query(DataSource).filter(DataSource.id == source_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    db.delete(source)
    db.commit()
    return {"deleted": source_id}


@app.get("/sources/{source_id}/schema")
def get_schema(source_id: str, db: Session = Depends(get_db)):
    """Returns the full database schema for a data source — shown in the UI."""
    source = db.query(DataSource).filter(DataSource.id == source_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    executor = SQLExecutor(source.conn_string)
    schema = executor.get_schema()
    executor.close()
    return {"schema": schema}


# ── Conversations ─────────────────────────────────────────────────────────────

@app.post("/conversations", response_model=ConversationResponse)
def create_conversation(data: ConversationCreate, db: Session = Depends(get_db)):
    """Creates a new chat session tied to a data source."""
    source = db.query(DataSource).filter(DataSource.id == data.data_source_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="Data source not found")

    conv = Conversation(
        id=str(uuid.uuid4()),
        data_source_id=data.data_source_id,
        title=data.title or "New conversation"
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv


@app.get("/conversations", response_model=list[ConversationResponse])
def list_conversations(db: Session = Depends(get_db)):
    return db.query(Conversation).order_by(Conversation.updated_at.desc()).all()


@app.get("/conversations/{conv_id}/results", response_model=list[AnalysisResultResponse])
def get_conversation_results(conv_id: str, db: Session = Depends(get_db)):
    """Returns all Q&A results for a conversation, in chronological order."""
    return (
        db.query(AnalysisResult)
        .filter(AnalysisResult.conversation_id == conv_id)
        .order_by(AnalysisResult.created_at.asc())
        .all()
    )


# ── Ask ───────────────────────────────────────────────────────────────────────

@app.post("/ask", response_model=AnalysisResultResponse)
def ask_question(
    request: QuestionRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """
    Main endpoint: submit a natural language question.
    Returns immediately with result_id + status=pending.
    Poll GET /results/{id} until status=done.

    The LangGraph agent runs in a background task:
    schema_inspector → sql_writer → sql_executor → chart_recommender → narrative_writer
    """
    conv = db.query(Conversation).filter(Conversation.id == request.conversation_id).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")

    source = db.query(DataSource).filter(DataSource.id == conv.data_source_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="Data source not found")

    # Auto-title the conversation from the first question
    if conv.title == "New conversation":
        conv.title = request.question[:60] + ("..." if len(request.question) > 60 else "")
        db.commit()

    result = AnalysisResult(
        id=str(uuid.uuid4()),
        conversation_id=request.conversation_id,
        question=request.question,
        status="pending"
    )
    db.add(result)
    db.commit()
    db.refresh(result)

    background_tasks.add_task(
        _run_agent,
        result_id=result.id,
        question=request.question,
        conn_string=source.conn_string,
        conversation_id=request.conversation_id
    )

    return result


@app.get("/results/{result_id}", response_model=AnalysisResultResponse)
def get_result(result_id: str, db: Session = Depends(get_db)):
    """Poll this endpoint to check analysis status."""
    result = db.query(AnalysisResult).filter(AnalysisResult.id == result_id).first()
    if not result:
        raise HTTPException(status_code=404, detail="Result not found")
    return result


# ── Stats ─────────────────────────────────────────────────────────────────────

@app.get("/stats", response_model=DashboardStats)
def get_stats(db: Session = Depends(get_db)):
    avg_ms = db.query(func.avg(AnalysisResult.total_time_ms)).filter(
        AnalysisResult.status == "done"
    ).scalar() or 0.0
    return DashboardStats(
        total_sources=db.query(func.count(DataSource.id)).scalar(),
        total_conversations=db.query(func.count(Conversation.id)).scalar(),
        total_questions=db.query(func.count(AnalysisResult.id)).filter(
            AnalysisResult.status == "done"
        ).scalar(),
        avg_response_ms=round(float(avg_ms), 1)
    )


# ── Background Task ───────────────────────────────────────────────────────────

def _run_agent(result_id: str, question: str, conn_string: str, conversation_id: str):
    """
    Runs the full LangGraph analytics pipeline in a background thread.
    Updates the AnalysisResult record when done.
    """
    from database.db import SessionLocal
    db = SessionLocal()
    start = time.time()

    try:
        result = db.query(AnalysisResult).filter(AnalysisResult.id == result_id).first()
        result.status = "running"
        db.commit()

        # Get conversation history for context-aware follow-ups
        previous = (
            db.query(AnalysisResult)
            .filter(
                AnalysisResult.conversation_id == conversation_id,
                AnalysisResult.status == "done",
                AnalysisResult.id != result_id
            )
            .order_by(AnalysisResult.created_at.desc())
            .limit(5)
            .all()
        )
        history = [
            {"question": r.question, "sql": r.sql_query, "narrative": r.narrative}
            for r in reversed(previous)
        ]

        # Run the LangGraph agent
        final_state = run_analysis(question, conn_string, history)

        # Save results
        elapsed = int((time.time() - start) * 1000)
        result.sql_query    = final_state.get("sql")
        result.sql_error    = final_state.get("sql_error")
        result.result_data  = final_state.get("query_result")
        result.row_count    = final_state.get("query_result", {}).get("row_count", 0) if final_state.get("query_result") else 0
        result.chart_config = final_state.get("chart_config")
        result.narrative    = final_state.get("narrative")
        result.agent_trace  = final_state.get("agent_trace", [])
        result.status       = final_state.get("status", "done")
        result.total_time_ms = elapsed
        db.commit()

    except Exception as e:
        result = db.query(AnalysisResult).filter(AnalysisResult.id == result_id).first()
        if result:
            result.status = "error"
            result.error_message = str(e)
            result.total_time_ms = int((time.time() - start) * 1000)
            db.commit()
    finally:
        db.close()
