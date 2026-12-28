import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.auth_routes import router as auth_router
from app.api.routes import MAX_FILE_SIZE, TOO_LARGE, router
from app.core.config import settings
from app.core.dependencies import get_auth_service, get_document_processor, get_rag_service
from app.core.upload_guard import UploadGuard

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s — %(message)s",
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Built before the first request, so that clearing up interrupted uploads
    # cannot run while another upload is in progress.
    get_document_processor()
    get_rag_service()  # stops here, with a clear message, if an API key is missing
    get_auth_service()  # hashes once, so not in the middle of a flood of sign-ins
    yield


app = FastAPI(
    lifespan=lifespan,
    title="LoanDoc AI",
    description="RAG-powered document Q&A for loan documents",
    version="1.0.0",
)

# 1 MB on top of the file limit leaves room for the form fields around the file.
app.add_middleware(
    UploadGuard,
    upload_path="/api/documents/upload",
    max_upload_bytes=MAX_FILE_SIZE + 1024 * 1024,
    max_bytes=256 * 1024,
    upload_error=TOO_LARGE,
)
# Added last so that it runs first, and the guard's errors carry CORS headers too.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)

@app.exception_handler(RequestValidationError)
async def invalid_request(_: Request, exc: RequestValidationError) -> JSONResponse:
    # Without `input`, which would send passwords and whole bodies back to the caller.
    detail = [{key: error[key] for key in ("loc", "msg", "type")} for error in exc.errors()]
    return JSONResponse({"detail": detail}, status_code=422)


app.include_router(router, prefix="/api")
app.include_router(auth_router, prefix="/api")


@app.get("/")
async def root():
    return {"message": "LoanDoc AI backend is running. Visit /docs for the API."}
