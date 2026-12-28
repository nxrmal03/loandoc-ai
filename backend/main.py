import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth_routes import router as auth_router
from app.api.routes import MAX_FILE_SIZE, router
from app.core.config import settings
from app.core.dependencies import get_document_processor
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
    yield


app = FastAPI(
    lifespan=lifespan,
    title="LoanDoc AI",
    description="RAG-powered document Q&A for loan documents",
    version="1.0.0",
)

# 1 MB on top of the file limit leaves room for the form fields around the file.
app.add_middleware(UploadGuard, max_bytes=MAX_FILE_SIZE + 1024 * 1024)
# Added last so that it runs first, and the guard's errors carry CORS headers too.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(router, prefix="/api")
app.include_router(auth_router, prefix="/api")


@app.get("/")
async def root():
    return {"message": "LoanDoc AI backend is running. Visit /docs for the API."}
