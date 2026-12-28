import logging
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
from app.services.document_processor import DocumentLimitError, DocumentProcessor
from app.services.llm import LLMUnavailableError
from app.services.rag_service import RAGService

logger = logging.getLogger(__name__)
router = APIRouter()

ALLOWED_EXTENSIONS = {".pdf", ".docx"}
MAX_FILE_SIZE = 50 * 1024 * 1024  # 50 MB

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

    content = file.file.read(MAX_FILE_SIZE + 1)
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail="File too large. Max 50 MB.")
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    if len(processor.list_documents(user.id)) >= settings.max_documents_per_user:
        raise HTTPException(status_code=409, detail=str(DocumentLimitError()))
    if not upload_limiter.allow(user.id):
        raise HTTPException(status_code=429, detail="Too many uploads. Please try again later.")

    try:
        meta = processor.process_upload(
            user_id=user.id,
            filename=file.filename,
            content=content,
            content_type=file.content_type or "application/octet-stream",
        )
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

@router.get("/health", response_model=HealthResponse)
def health_check(rag: RAG) -> HealthResponse:
    chroma_ok = rag.is_healthy()
    return HealthResponse(
        status="ok" if chroma_ok else "degraded",
        chroma_connected=chroma_ok,
    )
