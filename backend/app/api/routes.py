import asyncio
import logging
import time
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from app.core.config import settings
from app.core.dependencies import (
    get_current_user,
    get_document_processor,
    get_rag_service,
    query_limiter,
    upload_limiter,
)
from app.models.schemas import (
    DocumentListResponse,
    DocumentUploadResponse,
    HealthResponse,
    QueryRequest,
    QueryResponse,
)
from app.services.auth_service import User
from app.services.document_processor import (
    DocumentLimitError,
    DocumentProcessor,
    ProcessorBusyError,
)
from app.services.llm import LLMUnavailableError
from app.services.rag_service import RAGService

logger = logging.getLogger(__name__)
router = APIRouter()

ALLOWED_EXTENSIONS = {".pdf", ".docx"}
MAX_FILE_SIZE = 25 * 1024 * 1024  # 25 MB
TOO_LARGE = "File too large. Max 25 MB."

CurrentUser = Annotated[User, Depends(get_current_user)]
Processor = Annotated[DocumentProcessor, Depends(get_document_processor)]
RAG = Annotated[RAGService, Depends(get_rag_service)]

# These are plain `def` handlers on purpose: parsing, embedding and SQLite all block,
# and FastAPI runs `def` handlers in a thread so that other requests carry on.


# ── Documents ──────────────────────────────────────────────────────────────────

@router.post(
    "/documents/upload",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
def upload_document(
    user: CurrentUser,
    file: Annotated[UploadFile, File(description="PDF or DOCX document")],
    processor: Processor,
) -> DocumentUploadResponse:
    if not file.filename:
        raise HTTPException(status_code=400, detail="Filename is required.")

    suffix = Path(file.filename).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{suffix}'. Upload a PDF or DOCX.",
        )

    # The file stays on disk, unread, until it is this upload's turn.
    size = file.size or 0
    if size > MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail=TOO_LARGE)
    if not size:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    if len(processor.list_documents(user.id)) >= settings.max_documents_per_user:
        raise HTTPException(status_code=409, detail=str(DocumentLimitError()))
    if not upload_limiter.allow(user.id):
        raise HTTPException(status_code=429, detail="Too many uploads. Please try again later.")

    try:
        meta = processor.process_upload(
            user_id=user.id,
            filename=file.filename,
            source=file.file,
            size=size,
            content_type=file.content_type or "application/octet-stream",
        )
    except ProcessorBusyError as exc:
        upload_limiter.refund(user.id)
        raise HTTPException(
            status_code=503, detail=str(exc), headers={"Retry-After": "60"}
        ) from exc
    except DocumentLimitError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except LLMUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Document processing error")
        raise HTTPException(status_code=500, detail="Document processing failed.") from exc

    return DocumentUploadResponse(**meta.model_dump())


@router.get("/documents", response_model=DocumentListResponse)
def list_documents(user: CurrentUser, processor: Processor) -> DocumentListResponse:
    docs = processor.list_documents(user.id)
    return DocumentListResponse(documents=docs, total=len(docs))


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(document_id: str, user: CurrentUser, processor: Processor) -> None:
    try:
        deleted = processor.delete_document(user.id, document_id)
    except Exception as exc:
        logger.exception("Document deletion error")
        raise HTTPException(status_code=500, detail="Could not delete the document.") from exc
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Document '{document_id}' not found.")


# ── Query ──────────────────────────────────────────────────────────────────────

@router.post("/query", response_model=QueryResponse)
def query_documents(body: QueryRequest, user: CurrentUser, rag: RAG) -> QueryResponse:
    if not query_limiter.allow(user.id):
        raise HTTPException(status_code=429, detail="Too many questions. Please wait a minute.")
    try:
        return rag.query(
            user_id=user.id,
            query=body.query,
            document_ids=body.document_ids,
            conversation_id=body.conversation_id,
            history=body.history,
        )
    except LLMUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("RAG query error")
        raise HTTPException(status_code=500, detail="Query processing failed.") from exc


# ── Health ─────────────────────────────────────────────────────────────────────

# The check has its own thread and the handler is async, so a busy thread pool
# cannot make the server look dead.
HEALTH_MAX_AGE = 5.0  # seconds a result is reused
_health_pool = ThreadPoolExecutor(1, thread_name_prefix="health")
_health_check: Future | None = None


def _probe() -> tuple[bool, float]:
    try:
        ok = get_rag_service().is_healthy()
    except Exception as exc:
        logger.warning("Health check failed: %s", type(exc).__name__)
        ok = False
    return ok, time.monotonic()


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    global _health_check
    if _health_check is None or (
        _health_check.done() and time.monotonic() - _health_check.result()[1] > HEALTH_MAX_AGE
    ):
        _health_check = _health_pool.submit(_probe)
    try:
        chroma_ok, _ = await asyncio.wait_for(
            asyncio.shield(asyncio.wrap_future(_health_check)), HEALTH_MAX_AGE
        )
    except asyncio.TimeoutError:
        chroma_ok = False
    return HealthResponse(
        status="ok" if chroma_ok else "degraded",
        chroma_connected=chroma_ok,
    )
