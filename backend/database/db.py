"""
database/db.py
--------------
WHY THIS FILE EXISTS:
  The agent needs to persist every conversation and analysis run.
  This is the METADATA database (analytics_agent), NOT the database being queried.

  Stores:
    - DataSource: saved DB connections
    - Conversation: one per chat session with the agent
    - AgentStep: every node the LangGraph agent visited during a run
      (this powers the "Agent Trace" UI — lets you see every decision the AI made)
    - AnalysisResult: the final structured output (SQL + data + chart config + narrative)

KEY DESIGN: AgentStep table
  LangGraph agents traverse a graph of nodes. We log every node visit as an AgentStep.
  This gives you a complete audit trail: "The agent visited schema_inspector →
  sql_writer → sql_executor → chart_recommender → narrative_writer"
  This trace is extremely useful for debugging and for showing in interviews
  that you understand agentic AI architecture.
"""

from sqlalchemy import (
    create_engine, Column, String, Integer, Float,
    DateTime, Text, JSON, ForeignKey, Boolean
)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship
from datetime import datetime
import os

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://aa:aa_secret@db:5432/analytics_agent")
engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class DataSource(Base):
    """Saved database connection for a query target."""
    __tablename__ = "data_sources"

    id          = Column(String, primary_key=True)
    name        = Column(String, nullable=False)
    description = Column(Text)
    conn_string = Column(Text, nullable=False)
    created_at  = Column(DateTime, default=datetime.utcnow)

    conversations = relationship("Conversation", back_populates="data_source")


class Conversation(Base):
    """
    One per chat session. Contains the full history of Q&A turns.
    A conversation is tied to one data source — all questions in that session
    are answered against that same database.
    """
    __tablename__ = "conversations"

    id             = Column(String, primary_key=True)
    data_source_id = Column(String, ForeignKey("data_sources.id"))
    title          = Column(String)             # auto-generated from first question
    created_at     = Column(DateTime, default=datetime.utcnow)
    updated_at     = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    data_source = relationship("DataSource", back_populates="conversations")
    results     = relationship("AnalysisResult", back_populates="conversation", cascade="all, delete")


class AnalysisResult(Base):
    """
    One per question answered. Stores the complete agent output:
    - The original question
    - The SQL that was generated and executed
    - The raw data returned
    - The chart configuration (type, axes, title)
    - The narrative explanation
    - The full agent trace (every step the LangGraph agent took)
    """
    __tablename__ = "analysis_results"

    id              = Column(String, primary_key=True)
    conversation_id = Column(String, ForeignKey("conversations.id"))
    question        = Column(Text, nullable=False)       # user's natural language question
    sql_query       = Column(Text)                       # generated SQL
    sql_error       = Column(Text)                       # if SQL failed
    result_data     = Column(JSON)                       # query result rows
    row_count       = Column(Integer)
    chart_config    = Column(JSON)                       # {type, x_col, y_col, title, description}
    narrative       = Column(Text)                       # Claude's plain-English answer
    agent_trace     = Column(JSON)                       # list of {node, input, output, duration_ms}
    status          = Column(String, default="pending")  # pending | running | done | error
    error_message   = Column(Text)
    total_time_ms   = Column(Integer)
    created_at      = Column(DateTime, default=datetime.utcnow)

    conversation = relationship("Conversation", back_populates="results")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def create_tables():
    Base.metadata.create_all(bind=engine)
