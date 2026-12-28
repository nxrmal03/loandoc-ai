"""
Document ingestion pipeline:
  1. Save the uploaded file to disk
  2. Extract text (PDF via pypdf, with ocr.py reading scanned pages; DOCX via python-docx)
  3. Chunk with RecursiveCharacterTextSplitter
  4. Embed on this machine and store in a persistent local Chroma collection
  5. Record the document in SQLite

A failure at any step removes everything the upload had written. An upload cut off
by a restart is listed in pending_uploads and is removed at the next start.

One upload is processed at a time, to fit a small server.
"""
import ctypes
import gc
import json
import logging
import shutil
import subprocess
import sys
import threading
import uuid
import zipfile
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import BinaryIO

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.core.config import settings
from app.core.database import Database
from app.models.schemas import DocumentMeta
from app.services.llm import build_embeddings
from app.services.ocr import TOO_LARGE_EXIT

logger = logging.getLogger(__name__)

INDEX_BATCH = 50  # chunks embedded and stored at a time
# A DOCX is a zip file, so its size says little about what it unpacks to.
MAX_DOCX_UNPACKED = 100 * 1024 * 1024
MAX_DOCX_XML = 20 * 1024 * 1024  # XML takes many times its size once parsed
MAX_DOCX_TAGS = 500_000  # and memory follows the number of elements
MAX_CHUNKS = 5000  # per document, about 4 million characters
UPLOAD_WAIT_SECONDS = 60.0
MAX_UPLOADS_HELD = 4  # the one in progress and those waiting for it
SCRUB_SCRIPT = Path(__file__).with_name("scrub.py")
OCR_SCRIPT = Path(__file__).with_name("ocr.py")
OCR_SECONDS_PER_PAGE = 60
# A page with an image and less text than this is read as a scan, because its text
# layer is probably only a stamp or a page number.
SCAN_TEXT_CHARS = 100


class DocumentLimitError(Exception):
    def __init__(self) -> None:
        super().__init__(
            f"You have reached the limit of {settings.max_documents_per_user} "
            "documents. Delete one first."
        )


def _docx_too_large(path: Path) -> bool:
    """Judge a DOCX by what it unpacks to, without parsing it."""
    with zipfile.ZipFile(path) as archive:
        members = archive.infolist()
        # zipfile never unpacks more than the size a member declares.
        if sum(m.file_size for m in members) > MAX_DOCX_UNPACKED:
            return True
        xml = [m for m in members if m.filename.endswith((".xml", ".rels"))]
        if sum(m.file_size for m in xml) > MAX_DOCX_XML:
            return True
        tags = 0
        for member in xml:
            with archive.open(member) as part:
                while block := part.read(1024 * 1024):
                    tags += block.count(b"<")
        return tags > MAX_DOCX_TAGS


def _tune_allocator() -> None:
    """Keep glibc from holding on to large blocks, which it otherwise does more
    and more as uploads go by: give each its own mapping, and use two arenas."""
    try:
        libc = ctypes.CDLL(None)
        libc.mallopt(-3, 1024 * 1024)  # M_MMAP_THRESHOLD
        libc.mallopt(-8, 2)  # M_ARENA_MAX
    except (OSError, AttributeError, TypeError):  # not glibc
        pass


def _release_memory() -> None:
    """Hand freed memory back to the system, which glibc is slow to do."""
    gc.collect()  # pypdf objects refer to each other in cycles
    try:
        ctypes.CDLL(None).malloc_trim(0)
    except (OSError, AttributeError, TypeError):
        pass


class ProcessorBusyError(Exception):
    def __init__(self) -> None:
        super().__init__(
            "The server is busy with another upload. Please try again in a minute."
        )


def _has_image(page) -> bool:
    if "/Resources" not in page or "/XObject" not in page["/Resources"]:
        return False
    xobjects = page["/Resources"]["/XObject"].values()
    return any(x.get_object().get("/Subtype") == "/Image" for x in xobjects)


class DocumentProcessor:
    def __init__(self, db: Database) -> None:
        self._db = db
        self._upload_dir = settings.upload_dir_abs
        self._upload_dir.mkdir(parents=True, exist_ok=True)
        settings.chroma_db_path_abs.mkdir(parents=True, exist_ok=True)

        self._splitter = RecursiveCharacterTextSplitter(
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
            separators=["\n\n", "\n", ". ", " ", ""],
        )
        _tune_allocator()
        self._upload_slot = threading.BoundedSemaphore(1)
        self._uploads_held = threading.BoundedSemaphore(MAX_UPLOADS_HELD)
        # Held while Chroma is written to, so that nothing writes during a scrub.
        self._write_lock = threading.Lock()
        self._vectorstore = Chroma(
            # A new name, because chunks in the old "loandoc_chunks" have no owner.
            collection_name="loandoc_user_chunks",
            embedding_function=build_embeddings(),
            persist_directory=str(settings.chroma_db_path_abs),
            collection_configuration={"hnsw": {"space": "cosine"}},
        )
        self._remove_interrupted_uploads()
        try:
            self._scrub()  # text left by a stop part-way, or by an earlier version
        except Exception as exc:
            logger.warning("Could not scrub deleted text: %s", type(exc).__name__)

    # ── Public API ─────────────────────────────────────────────────────────────

    def process_upload(
        self, user_id: str, filename: str, source: BinaryIO, size: int, content_type: str
    ) -> DocumentMeta:
        """Save, parse, chunk, embed, and index an uploaded document."""
        if not self._uploads_held.acquire(blocking=False):
            raise ProcessorBusyError
        try:
            if not self._upload_slot.acquire(timeout=UPLOAD_WAIT_SECONDS):
                raise ProcessorBusyError
            try:
                return self._process(user_id, filename, source, size, content_type)
            finally:
                _release_memory()
                self._upload_slot.release()
        finally:
            self._uploads_held.release()

    def _process(
        self, user_id: str, filename: str, source: BinaryIO, size: int, content_type: str
    ) -> DocumentMeta:
        document_id = str(uuid.uuid4())
        suffix = Path(filename).suffix.lower()
        dest = self._path_for(document_id, filename)

        with self._db.connect() as conn:
            conn.execute("INSERT INTO pending_uploads VALUES (?, ?)", (document_id, suffix))
        try:
            with dest.open("wb") as out:
                shutil.copyfileobj(source, out)
            chunks = self._splitter.split_documents(self._extract(dest, suffix, filename))
            if not chunks:
                raise ValueError(f"No readable text found in '{filename}'.")
            if len(chunks) > MAX_CHUNKS:
                raise ValueError(f"'{filename}' has too much text. Please split the file.")

            ids = [f"{document_id}_chunk_{i}" for i in range(len(chunks))]
            for chunk, chunk_id in zip(chunks, ids):
                chunk.metadata.update(
                    user_id=user_id,
                    document_id=document_id,
                    chunk_id=chunk_id,
                    filename=filename,
                )
            for i in range(0, len(chunks), INDEX_BATCH):
                batch = slice(i, i + INDEX_BATCH)
                self._add_chunks(chunks[batch], ids[batch])

            meta = DocumentMeta(
                document_id=document_id,
                filename=filename,
                file_size_bytes=size,
                chunk_count=len(chunks),
                uploaded_at=datetime.now(timezone.utc),
                content_type=content_type,
            )
            self._save_meta(user_id, meta)
        except Exception:
            if self._remove_content(document_id, dest):
                self._forget_pending(document_id)
            raise

        logger.info("Indexed %d chunks for document %s", len(chunks), document_id)
        return meta

    def list_documents(self, user_id: str) -> list[DocumentMeta]:
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM documents WHERE user_id = ? ORDER BY uploaded_at", (user_id,)
            ).fetchall()
        return [DocumentMeta(**dict(row)) for row in rows]

    def delete_document(self, user_id: str, document_id: str) -> bool:
        """Remove a document everywhere. Returns False if the user has no such document."""
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT filename FROM documents WHERE document_id = ? AND user_id = ?",
                (document_id, user_id),
            ).fetchone()
        if row is None:
            return False

        # The record goes last, so that a failed delete can be tried again.
        self._delete_chunks(document_id)
        self._path_for(document_id, row["filename"]).unlink(missing_ok=True)
        with self._db.connect() as conn:
            conn.execute("DELETE FROM documents WHERE document_id = ?", (document_id,))
        self._db.checkpoint()
        logger.info("Deleted document %s", document_id)
        return True

    def get_vectorstore(self) -> Chroma:
        return self._vectorstore

    # ── Storage helpers ────────────────────────────────────────────────────────

    def _path_for(self, document_id: str, filename: str) -> Path:
        return self._upload_dir / f"{document_id}{Path(filename).suffix.lower()}"

    def _delete_chunks(self, document_id: str) -> None:
        with self._write_lock:
            self._vectorstore.delete(where={"document_id": document_id})
            self._scrub()

    def _scrub(self) -> None:
        """Remove deleted text from Chroma's files. See scrub.py.

        A separate process, because a second SQLite library in this one would not
        see Chroma's file locks and could corrupt the database.
        """
        database = settings.chroma_db_path_abs / "chroma.sqlite3"
        subprocess.run(
            [sys.executable, "-I", str(SCRUB_SCRIPT), str(database)], check=True, timeout=120
        )

    def _remove_content(self, document_id: str, dest: Path) -> bool:
        """Remove an unfinished upload. Returns False if something could not be removed."""
        try:
            dest.unlink(missing_ok=True)
            self._delete_chunks(document_id)
        except Exception as exc:
            logger.error(
                "Could not remove failed upload %s: %s", document_id, type(exc).__name__
            )
            return False
        return True

    def _forget_pending(self, document_id: str) -> None:
        with self._db.connect() as conn:
            conn.execute("DELETE FROM pending_uploads WHERE document_id = ?", (document_id,))

    def _remove_interrupted_uploads(self) -> None:
        """Clear up after uploads that a restart cut off. Nothing else is touched."""
        with self._db.connect() as conn:
            rows = conn.execute("SELECT document_id, suffix FROM pending_uploads").fetchall()
        for row in rows:
            document_id = row["document_id"]
            dest = self._upload_dir / f"{document_id}{row['suffix']}"
            if self._remove_content(document_id, dest):
                self._forget_pending(document_id)
                logger.info("Removed interrupted upload %s", document_id)

    def _save_meta(self, user_id: str, meta: DocumentMeta) -> None:
        with self._db.connect() as conn:
            # Take the write lock before counting, so that parallel uploads cannot
            # both fit into the last free place.
            conn.execute("BEGIN IMMEDIATE")
            (count,) = conn.execute(
                "SELECT COUNT(*) FROM documents WHERE user_id = ?", (user_id,)
            ).fetchone()
            if count >= settings.max_documents_per_user:
                raise DocumentLimitError()
            conn.execute(
                "INSERT INTO documents (document_id, user_id, filename, file_size_bytes, "
                "chunk_count, uploaded_at, content_type) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (meta.document_id, user_id, meta.filename, meta.file_size_bytes,
                 meta.chunk_count, meta.uploaded_at.isoformat(), meta.content_type),
            )
            conn.execute(
                "DELETE FROM pending_uploads WHERE document_id = ?", (meta.document_id,)
            )

    # ── Text extraction ────────────────────────────────────────────────────────

    def _extract(self, path: Path, suffix: str, filename: str) -> list[Document]:
        if suffix == ".pdf":
            # pypdf reads an open file as it goes, but copies a path into memory.
            with path.open("rb") as stream:
                pages, scanned = self._read_pdf(stream, filename)
            pages.update(self._ocr(path, scanned, filename))
            return [
                Document(page_content=text, metadata={"page_num": num})
                for num, text in sorted(pages.items())
            ]
        if suffix == ".docx":
            return self._extract_docx(path, filename)
        raise ValueError(f"Unsupported file type: {suffix}. Only PDF and DOCX are accepted.")

    def _read_pdf(self, stream: BinaryIO, filename: str) -> tuple[dict[int, str], list[int]]:
        """Return the text of each page, and the numbers of the pages to read as scans."""
        from pypdf import PdfReader

        pages: dict[int, str] = {}
        scanned: list[int] = []
        try:
            reader = PdfReader(stream)
            if reader.is_encrypted and not reader.decrypt(""):
                raise ValueError(f"'{filename}' is password-protected. Remove the password first.")
            for page_num, page in enumerate(reader.pages, start=1):
                text = (page.extract_text() or "").strip()
                if text:
                    pages[page_num] = text
                if (
                    not text and "/Resources" in page and "/XObject" in page["/Resources"]
                ) or (len(text) < SCAN_TEXT_CHARS and _has_image(page)):
                    # Little or no text but there is an image: most likely a scan.
                    scanned.append(page_num)
        except ValueError:
            raise
        except Exception as exc:
            logger.warning("Could not read PDF: %s", type(exc).__name__)
            raise ValueError(f"'{filename}' could not be read as a PDF.") from exc

        return pages, scanned

    def _ocr(self, path: Path, scanned: list[int], filename: str) -> dict[int, str]:
        """Read the scanned pages. Pages where nothing is found are left out."""
        if not scanned:
            return {}
        if not settings.ocr_max_pages:
            raise ValueError(
                f"'{filename}' has scanned pages, which this server is not set up to read."
            )
        if len(scanned) > settings.ocr_max_pages:
            raise ValueError(
                f"'{filename}' has {len(scanned)} scanned pages. "
                f"The limit is {settings.ocr_max_pages}, so please split the file."
            )
        done = subprocess.run(
            [sys.executable, "-I", str(OCR_SCRIPT), str(path), *map(str, scanned)],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,  # it could repeat document text
            timeout=60 + OCR_SECONDS_PER_PAGE * len(scanned),
        )
        if done.returncode == TOO_LARGE_EXIT:
            raise ValueError(
                f"Page {done.stdout.decode().strip()} of '{filename}' is too large to read. "
                "Scan it at a lower resolution."
            )
        done.check_returncode()
        return {int(num): text for num, text in json.loads(done.stdout).items() if text}

    def _add_chunks(self, chunks: list[Document], ids: list[str]) -> None:
        with self._write_lock:
            self._vectorstore.add_documents(chunks, ids=ids)

    def _extract_docx(self, path: Path, filename: str) -> list[Document]:
        from docx import Document as DocxDocument

        try:
            too_large = _docx_too_large(path)
        except Exception as exc:
            logger.warning("Could not read DOCX: %s", type(exc).__name__)
            raise ValueError(f"'{filename}' could not be read as a DOCX.") from exc
        if too_large:
            raise ValueError(f"'{filename}' is too large once unpacked. Please split the file.")
        try:
            blocks = list(self._docx_blocks(DocxDocument(str(path))))
        except Exception as exc:
            logger.warning("Could not read DOCX: %s", type(exc).__name__)
            raise ValueError(f"'{filename}' could not be read as a DOCX.") from exc
        # DOCX files don't store page numbers, so none are recorded.
        return [Document(page_content="\n".join(blocks))] if blocks else []

    @classmethod
    def _docx_blocks(cls, container) -> Iterator[str]:
        """Yield paragraphs and table rows in document order."""
        from docx.table import Table

        for item in container.iter_inner_content():
            if not isinstance(item, Table):
                if item.text.strip():
                    yield item.text.strip()
                continue
            for row in item.rows:
                cells: list[str] = []
                previous = None
                for cell in row.cells:
                    if cell._tc is previous:  # a merged cell is repeated for each column
                        continue
                    previous = cell._tc
                    cells.append(" ".join(cls._docx_blocks(cell)))
                if any(cells):
                    yield " | ".join(cells)
