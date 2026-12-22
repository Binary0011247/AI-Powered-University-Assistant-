"""Pydantic request and response schemas."""

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class LoginRequest(BaseModel):
    """Login accepts credentials only. Role and user_id are never client-supplied."""

    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=1)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class CurrentUserResponse(BaseModel):
    user_id: int
    role: str
    department_id: int
    email: EmailStr
    student_roll: str | None


class ChatRequest(BaseModel):
    """Chat accepts a query only. Identity cannot be supplied by the client."""

    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1)
    session_id: str | None = None


class ChatResponse(BaseModel):
    answer: str
    language: str
    mode: str
    retrieved_ids: list[int]
    decision: str
    latency_ms: int
    cache_hit: bool


class ErrorResponse(BaseModel):
    error: str
    detail: str


class AuditLogEntry(BaseModel):
    id: int
    user_id: int
    role: str
    pipeline_mode: str
    query: str
    language: str
    retrieved_ids: str
    sql_text: str | None
    decision: str
    latency_ms: int
    response_preview: str


class AuditLogResponse(BaseModel):
    items: list[AuditLogEntry]
    limit: int
    offset: int
