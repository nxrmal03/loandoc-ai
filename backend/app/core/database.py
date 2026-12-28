"""SQLite storage for accounts, sessions and document metadata."""
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            TEXT PRIMARY KEY,
    email         TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id    TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS documents (
    document_id     TEXT PRIMARY KEY,
    user_id         TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    filename        TEXT NOT NULL,
    file_size_bytes INTEGER NOT NULL,
    chunk_count     INTEGER NOT NULL,
    uploaded_at     TEXT NOT NULL,
    content_type    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS documents_by_user ON documents(user_id, uploaded_at);
-- Uploads that have started writing and have no document row yet.
CREATE TABLE IF NOT EXISTS pending_uploads (
    document_id TEXT PRIMARY KEY,
    suffix      TEXT NOT NULL
);
"""


class Database:
    def __init__(self, path: Path) -> None:
        self._path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.executescript(SCHEMA)

    def checkpoint(self) -> None:
        """Empty the write-ahead log, which still holds earlier copies of rows."""
        with self.connect() as conn:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """One connection per use: commits on success, rolls back on error."""
        conn = sqlite3.connect(self._path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA secure_delete = ON")  # overwrite deleted rows with zeros
        try:
            with conn:
                yield conn
        finally:
            conn.close()
