from datetime import datetime
from typing import Annotated, Literal, Optional

from pydantic import BaseModel, Field, StringConstraints


# ── Auth schemas ───────────────────────────────────────────────────────────────

Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    ),
]


class LoginRequest(BaseModel):
    email: Email
    password: str = Field(..., min_length=1, max_length=200)


class RegisterRequest(BaseModel):
    email: Email
    password: str = Field(..., min_length=10, max_length=200)
    signup_code: str = Field("", max_length=200)


class UserResponse(BaseModel):
    email: str


class SessionResponse(BaseModel):
    token: str
    user: UserResponse


class AuthConfigResponse(BaseModel):
    signup_code_required: bool


# ── Document schemas ───────────────────────────────────────────────────────────

class DocumentMeta(BaseModel):
    document_id: str
    filename: str
    file_size_bytes: int
    chunk_count: int
    uploaded_at: datetime
    content_type: str


class DocumentUploadResponse(DocumentMeta):
    status: str = "processed"


class DocumentListResponse(BaseModel):
    documents: list[DocumentMeta]
    total: int


# ── Query schemas ──────────────────────────────────────────────────────────────

class HistoryMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=4000)


class QueryRequest(BaseModel):
    query: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
    ]
    document_ids: Optional[list[str]] = Field(None, max_length=500)  # None = all documents
    conversation_id: Optional[str] = Field(None, max_length=100)
    # Earlier messages, oldest first. The server does not store conversations.
    history: list[HistoryMessage] = Field(default_factory=list, max_length=10)


class SourceChunk(BaseModel):
    document_id: str
    filename: str
    chunk_id: str
    page_num: Optional[int] = None
    text_preview: str  # first 300 chars of chunk
    relevance_score: float


class QueryResponse(BaseModel):
    answer: str
    sources: list[SourceChunk]
    conversation_id: str
    model_used: Optional[str] = None  # None when no model was needed


# ── Health schema ──────────────────────────────────────────────────────────────

class HealthResponse(BaseModel):
    status: str
    chroma_connected: bool
    version: str = "1.0.0"
