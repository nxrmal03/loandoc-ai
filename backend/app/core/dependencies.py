"""Shared FastAPI dependencies: singleton services and the signed-in user."""
from functools import lru_cache
from typing import Annotated, Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import settings
from app.core.database import Database
from app.core.rate_limit import RateLimiter
from app.services.auth_service import AuthService, User
from app.services.document_processor import DocumentProcessor
from app.services.llm import LLMClient
from app.services.rag_service import RAGService

# 10 wrong passwords per email in 15 minutes; 30 new accounts an hour overall.
failed_login_limiter = RateLimiter(10, 15 * 60)
signup_limiter = RateLimiter(30, 60 * 60)
query_limiter = RateLimiter(settings.queries_per_minute, 60)
upload_limiter = RateLimiter(settings.uploads_per_hour, 60 * 60)

_bearer = HTTPBearer(auto_error=False)


@lru_cache(maxsize=1)
def get_database() -> Database:
    return Database(settings.database_path_abs)


@lru_cache(maxsize=1)
def get_auth_service() -> AuthService:
    return AuthService(get_database())


@lru_cache(maxsize=1)
def get_llm() -> LLMClient:
    return LLMClient()


@lru_cache(maxsize=1)
def get_document_processor() -> DocumentProcessor:
    return DocumentProcessor(get_database(), get_llm())


@lru_cache(maxsize=1)
def get_rag_service() -> RAGService:
    return RAGService(get_document_processor().get_vectorstore(), get_llm())


def get_token(
    credentials: Annotated[Optional[HTTPAuthorizationCredentials], Depends(_bearer)],
) -> str:
    return credentials.credentials if credentials else ""


def get_current_user(
    token: Annotated[str, Depends(get_token)],
    auth: Annotated[AuthService, Depends(get_auth_service)],
) -> User:
    user = auth.user_for_token(token) if token else None
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Please sign in.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user
