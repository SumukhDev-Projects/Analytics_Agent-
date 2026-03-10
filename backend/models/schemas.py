from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime


class DataSourceCreate(BaseModel):
    name: str
    description: Optional[str] = None
    conn_string: str


class DataSourceResponse(BaseModel):
    id: str
    name: str
    description: Optional[str]
    created_at: datetime
    class Config: from_attributes = True


class ConversationCreate(BaseModel):
    data_source_id: str
    title: Optional[str] = None


class ConversationResponse(BaseModel):
    id: str
    data_source_id: Optional[str]
    title: Optional[str]
    created_at: datetime
    updated_at: datetime
    class Config: from_attributes = True


class QuestionRequest(BaseModel):
    conversation_id: str
    question: str


class AnalysisResultResponse(BaseModel):
    id: str
    conversation_id: Optional[str]
    question: str
    sql_query: Optional[str]
    sql_error: Optional[str]
    result_data: Optional[dict]
    row_count: Optional[int]
    chart_config: Optional[dict]
    narrative: Optional[str]
    agent_trace: Optional[list]
    status: str
    error_message: Optional[str]
    total_time_ms: Optional[int]
    created_at: datetime
    class Config: from_attributes = True


class DashboardStats(BaseModel):
    total_sources: int
    total_conversations: int
    total_questions: int
    avg_response_ms: float
