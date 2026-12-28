from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # API key
    google_api_key: str

    # Storage
    chroma_db_path: str = "./chroma_db"
    upload_dir: str = "./data/uploads"
    database_path: str = "./data/loandoc.db"

    # RAG tuning
    chunk_size: int = 1000
    chunk_overlap: int = 200
    retrieval_top_k: int = 5
    min_relevance: float = 0.5  # cosine similarity below which a chunk is ignored

    # Models
    primary_llm: str = "gemini-3.5-flash-lite"
    fallback_llm: str = "gemini-3.1-flash-lite"
    embedding_model: str = "models/gemini-embedding-001"

    # Scanned PDFs: most pages per document that Gemini will transcribe
    ocr_max_pages: int = 60

    # Accounts and limits
    signup_code: str = ""  # when set, people need this code to register
    session_days: int = 7
    max_documents_per_user: int = 100
    queries_per_minute: int = 20
    uploads_per_hour: int = 30

    # Server
    cors_origins: str = "http://localhost:5173"

    @property
    def cors_origins_list(self) -> list[str]:
        # Browsers send origins without a trailing slash, so one here would never match.
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]

    @property
    def chroma_db_path_abs(self) -> Path:
        return Path(self.chroma_db_path).resolve()

    @property
    def upload_dir_abs(self) -> Path:
        return Path(self.upload_dir).resolve()

    @property
    def database_path_abs(self) -> Path:
        return Path(self.database_path).resolve()


settings = Settings()
