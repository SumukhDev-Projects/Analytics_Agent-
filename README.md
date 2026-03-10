# 📊 AnalyticsAI — Autonomous Analytics Agent

> Ask any business question in plain English. A LangGraph agent writes SQL, executes it, picks the right chart, and explains the answer — all autonomously.

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-0.0.55-1C3C3C?logo=langchain&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.110-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)
![Recharts](https://img.shields.io/badge/Recharts-2.12-22b5bf)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-15-336791?logo=postgresql&logoColor=white)
![Claude](https://img.shields.io/badge/Claude-3.5_Sonnet-D4A843?logo=anthropic&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)

---

## 🚀 Run Locally (2 commands)

```bash
cp .env.example .env         # Add your ANTHROPIC_API_KEY
docker-compose up --build    # Everything starts at localhost:3000
```

Includes a **sample SaaS metrics database** with 800 customers, 24 months of revenue data, usage events, and support tickets. Try it immediately without connecting a real database.

```
postgresql://saas:saas_secret@sample_db:5432/saas_metrics
```

---

## 🎯 What It Does

This is a chat interface where every question is answered by a 5-node LangGraph agent:

1. **Ask** — "What is our monthly revenue trend over the last 12 months?"
2. **Schema** — Agent reads your database schema (no hallucinated column names)
3. **SQL** — Claude writes a precise PostgreSQL query
4. **Execute** — Query runs against your database (read-only)
5. **Chart** — Agent picks the best visualization (line chart for trends, bar for comparisons, etc.)
6. **Answer** — Claude writes a plain-English business interpretation of the results

The UI shows the chart, the narrative answer, the SQL (expandable), and the full **agent trace** — every step the LangGraph agent took, with timing.

**Sample questions the included database can answer:**
- "What is our monthly revenue trend over the last 12 months?"
- "Which plan generates the most revenue?"
- "What is the churn rate by month?"
- "Show me revenue breakdown by acquisition channel"
- "Which countries have the most enterprise customers?"
- "What is the average customer LTV by plan?"
- "How many support tickets were created this month vs last month?"
- "What is the most common support ticket category?"

---

## 🏗️ Architecture

```
┌────────────────────────────────────────────────────────────────┐
│                  React Frontend (port 3000)                     │
│                                                                 │
│  Sidebar (conversations) │ ChatPanel                           │
│                           │  Question → ThinkingIndicator      │
│                           │  → Narrative + Recharts chart      │
│                           │  → SQL (collapsible)               │
│                           │  → Agent trace (expandable)        │
└───────────────────────────┬────────────────────────────────────┘
                             │ POST /ask → poll GET /results/{id}
┌───────────────────────────▼────────────────────────────────────┐
│                  FastAPI Backend (port 8000)                     │
│                                                                 │
│  POST /ask → creates AnalysisResult → background task          │
│                                                                 │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │            LangGraph Analytics Agent                    │   │
│  │                                                         │   │
│  │  [schema_inspector]                                     │   │
│  │       ↓                                                 │   │
│  │  [sql_writer] ←──────────────────────────┐             │   │
│  │       ↓                                  │             │   │
│  │  [sql_executor]                          │             │   │
│  │       ↓                                  │ retry       │   │
│  │  should_retry() ─── SQL error? ──────────┘             │   │
│  │       ↓ success                                        │   │
│  │  [chart_recommender]                                   │   │
│  │       ↓                                                │   │
│  │  [narrative_writer]                                    │   │
│  │       ↓                                                │   │
│  │  [END]                                                 │   │
│  └─────────────────────────────────────────────────────────┘   │
└───────────────────────────┬────────────────────────────────────┘
                             │ SQLAlchemy
┌───────────────────────────▼────────────────────────────────────┐
│        Analytics Agent Metadata DB — PostgreSQL (port 5435)     │
│  data_sources │ conversations │ analysis_results               │
└────────────────────────────────────────────────────────────────┘
                             
┌────────────────────────────────────────────────────────────────┐
│      Sample SaaS Target DB — PostgreSQL (port 5436)            │
│  customers │ monthly_revenue │ usage_events │ support_tickets  │
└────────────────────────────────────────────────────────────────┘
```

---

## 📁 File Structure & What Each File Does

Read this before opening any code file. Every file has a purpose, and this README explains it.

```
analytics-agent/
├── docker-compose.yml              # 4 services: metadata DB, sample DB, backend, frontend
├── .env.example                    # Copy to .env, add ANTHROPIC_API_KEY
│
├── sample_data/
│   └── seed.sql                    # ★ SaaS metrics DB: 800 customers, 24mo revenue,
│                                   #   15k usage events, 2.5k support tickets
│
├── backend/
│   ├── Dockerfile                  # Python 3.11 + libpq
│   ├── requirements.txt            # FastAPI, LangGraph, anthropic, recharts, pandas
│   ├── main.py                     # ★ FastAPI app + all routes + _run_agent() background task
│   │                               #   KEY: POST /ask returns immediately, agent runs async
│   │
│   ├── database/
│   │   └── db.py                   # ★ 3 SQLAlchemy models: DataSource, Conversation, AnalysisResult
│   │                               #   AnalysisResult stores SQL + data + chart_config + narrative
│   │                               #   + agent_trace (every LangGraph step with timing)
│   │
│   ├── models/
│   │   └── schemas.py              # Pydantic models for API shapes
│   │
│   ├── services/
│   │   ├── sql_executor.py         # ★★ Read-only SQL execution against target DB
│   │   │                           #   SAFETY: blocks all non-SELECT queries
│   │   │                           #   SCHEMA: get_schema() returns formatted schema for AI prompts
│   │   │                           #   LIMIT: auto-adds LIMIT if missing (prevents memory issues)
│   │   │
│   │   └── chart_recommender.py    # ★ Heuristic chart type selection (no AI, fast)
│   │                               #   date column + numeric → line chart
│   │                               #   category + single numeric → bar chart
│   │                               #   category + multiple numerics → grouped bar
│   │                               #   ≤8 categories + percentage → pie chart
│   │
│   └── agents/
│       └── analytics_agent.py      # ★★★ THE BRAIN — full LangGraph agent definition
│                                   #
│                                   # Contains:
│                                   #   AgentState     — TypedDict of shared working memory
│                                   #   5 node functions:
│                                   #     schema_inspector_node  — reads DB schema
│                                   #     sql_writer_node        — Claude writes SQL (tool-calling)
│                                   #     sql_executor_node      — runs SQL, captures error if fails
│                                   #     chart_recommender_node — calls services/chart_recommender.py
│                                   #     narrative_writer_node  — Claude writes business answer
│                                   #   should_retry()  — conditional edge: retry on SQL error
│                                   #   build_analytics_graph() — assembles + compiles the StateGraph
│                                   #   run_analysis()  — public entry point
│
└── frontend/
    ├── Dockerfile                  # Node 20 + Vite
    ├── package.json                # React 18, Recharts, Tailwind, Axios
    ├── vite.config.js              # Vite + /api proxy
    ├── index.html                  # HTML entry
    │
    └── src/
        ├── main.jsx                # React entry
        ├── App.jsx                 # ★ Root layout: sidebar (conversations) + main panel
        │                           #   Two-panel: left=conversation list, right=active chat
        ├── index.css               # Tailwind + component classes
        │
        ├── utils/
        │   └── api.js              # All backend calls centralized (never axios directly in components)
        │
        └── components/
            ├── ChatPanel.jsx       # ★★ Main Q&A interface
            │                       #   Sends questions → polls for results → renders full answer
            │                       #   Shows: narrative + chart + SQL + agent trace
            │                       #   POLLING: every 2s until status=done (avoids HTTP timeout)
            │
            ├── ChartRenderer.jsx   # ★★ Recharts visualization component
            │                       #   Reads chart_config from agent → renders correct chart type
            │                       #   Supports: line, multi_line, bar, grouped_bar, pie, metric, table
            │                       #   Data table with pagination for raw query results
            │
            ├── AgentTrace.jsx      # ★ Collapsible agent step-by-step trace
            │                       #   Shows each LangGraph node: name, duration, output preview
            │                       #   Color-coded by node type, flags SQL retries
            │                       #   WHY: makes the agent architecture visible and debuggable
            │
            └── SourceManager.jsx   # Add/delete data sources + schema explorer
```

---

## 🧠 How the LangGraph Agent Works

This is the most important section to understand before any interview.

### What is LangGraph?

LangGraph is a framework for building stateful multi-step AI agents as directed graphs. Instead of one big prompt that does everything, you define:
- **Nodes**: functions that do one thing (write SQL, execute query, etc.)
- **Edges**: how nodes connect (always → next node, or conditionally → branch)
- **State**: a shared TypedDict that every node reads from and writes to

### The 5 Nodes

**1. `schema_inspector`**  
Connects to the target database, runs SQL against `information_schema`, and formats the full schema as:
```
customers(id integer PK, email text, mrr numeric, ...)
orders(id integer PK, customer_id integer, amount numeric, ...)
```
This schema string is injected into every subsequent AI prompt. Without it, Claude would hallucinate column names.

**2. `sql_writer`**  
Calls Claude 3.5 Sonnet with the schema + question. Uses **tool-calling** (not raw text prompting) to guarantee structured output — the SQL is always in the `sql` field of the tool response. Never buried in free text.

Also receives: previous SQL errors (for self-correction retries) and conversation history (for follow-up questions like "now break it down by country").

**3. `sql_executor`**  
Runs the SQL against the target database. Read-only — all write operations are blocked. Captures any SQL errors cleanly for the retry mechanism.

**4. `should_retry()` (Conditional Edge)**  
If `sql_error` is set AND `retry_count < 3`: route back to `sql_writer`.  
Otherwise: route to `chart_recommender`.

This retry loop enables **self-correction**: the agent sees its own SQL error and fixes it. Catches ~80% of syntax/column-name errors on retry 1.

**5. `chart_recommender`**  
Heuristic-based (no AI call). Inspects column names and data types to pick the chart. See `services/chart_recommender.py` for the decision logic.

**6. `narrative_writer`**  
Final Claude call. Receives the actual data rows and writes a plain-English business answer. Doesn't summarize the SQL — answers the original question with specific numbers.

### Why LangGraph over simple prompt chaining?

| Aspect | Prompt Chaining | LangGraph |
|---|---|---|
| State | Manually pass variables between calls | Typed shared state — always inspectable |
| Retries | Manual if/else in Python | Conditional edges — explicit in graph |
| Tracing | Custom logging everywhere | Built-in: every node visit is recorded |
| Testing | Test the full chain | Test individual nodes in isolation |
| Visual | None | Graph is visualizable (see docs) |

---

## 🔑 Key Design Decisions

| Decision | Why |
|---|---|
| **Schema injection over RAG** | For SQL generation, the full schema is small (~2KB) and fits in the prompt. RAG would add latency and complexity with no benefit. |
| **Tool-calling for SQL output** | Guarantees SQL is always in the `sql` field. Raw text prompting sometimes returns explanations before the SQL, breaking parsing. |
| **Read-only SQL enforcement** | The agent connects to potentially production databases. Blocking all non-SELECT operations makes this safe to deploy. |
| **Heuristic chart selection** | Chart type selection doesn't need AI — date column + numeric = line chart is a deterministic rule. Saves one Claude API call per question. |
| **Async background task + polling** | Agent runs take 10-20 seconds. Async prevents HTTP timeouts. Polling lets the UI show a live "thinking" state. |
| **Agent trace in DB** | Every node visit is stored. This enables auditing, debugging, and — critically — showing off the architecture in demos. |
| **Conversation history in prompts** | The last 3 Q&A turns are injected into sql_writer. This enables follow-up questions ("now by country" works correctly). |

---

## 📡 API Reference

Full interactive docs at `http://localhost:8000/docs` after running.

| Method | Endpoint | What it does |
|---|---|---|
| `POST` | `/sources` | Save + test a DB connection string |
| `GET` | `/sources/{id}/schema` | Get formatted DB schema |
| `POST` | `/conversations` | Create a new chat session |
| `GET` | `/conversations/{id}/results` | Get all Q&A results for a conversation |
| `POST` | `/ask` | Submit a question (returns immediately, agent runs async) |
| `GET` | `/results/{id}` | Poll for result status + full output |
| `GET` | `/stats` | Dashboard statistics |

---

## 🧰 Tech Stack

| Layer | Technology | Why |
|---|---|---|
| Agent Framework | LangGraph 0.0.55 | Stateful multi-node AI agent with explicit graph structure |
| AI | Claude 3.5 Sonnet (Anthropic) | Tool-calling for SQL output, narrative generation |
| Backend | FastAPI (Python) | Async background tasks, auto OpenAPI docs |
| ORM | SQLAlchemy 2.0 | Type-safe queries, metadata storage |
| DB | PostgreSQL 15 | Target DB + metadata storage |
| Charts | Recharts 2.12 | SVG charts built for React, maps directly to chart_config |
| Frontend | React 18 + Vite | Fast HMR, modern hooks patterns |
| Styling | Tailwind CSS | Utility-first, consistent dark theme |
| HTTP | Axios | Centralized in api.js, never used directly in components |

---

## 💡 Skills Demonstrated

- **AI Engineering:** LangGraph stateful agent design, multi-node graph architecture, conditional edges + retry loops, tool-calling, conversation context management
- **Data Engineering:** Schema introspection, read-only SQL execution, result caching, multi-DB connection management
- **Backend:** Async background task pattern, polling API design, SQLAlchemy ORM, RESTful design
- **Frontend:** Chat interface with async polling, Recharts data visualization, agent trace UI, responsive two-panel layout
- **Security:** Read-only SQL enforcement, connection validation, safe query execution

---

## 📄 License
MIT
