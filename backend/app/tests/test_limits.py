"""Memory, size and busy limits, and that deleted text leaves the disk."""
import io
import socket
import sqlite3
import threading
import time
import zipfile
from pathlib import Path

import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.generic import (
    DecodedStreamObject,
    DictionaryObject,
    NameObject,
    NumberObject,
)

from app.core import dependencies
from app.core.config import settings
from app.core.rate_limit import RateLimiter
from app.services import auth_service, document_processor, llm
from app.tests.conftest import PASSWORD
from app.tests.fakes import WordEmbeddings, make_docx, make_pdf


def files_holding(phrase: str) -> list[str]:
    """Every file in the storage folders, journals included, that holds the phrase."""
    database = Path(settings.database_path_abs)
    paths = [
        *settings.chroma_db_path_abs.rglob("*"),
        *settings.upload_dir_abs.rglob("*"),
        *database.parent.glob(database.name + "*"),
    ]
    return [p.name for p in paths if p.is_file() and phrase.encode() in p.read_bytes()]


@pytest.mark.parametrize("name", ["deleteme.pdf", "deleteme.docx"])
def test_deleted_text_leaves_the_disk(client, upload, name):
    kept = upload(client, "kept.pdf", make_pdf("Keepsake terms stay.")).json()["document_id"]
    content = (
        make_pdf("Xylograph borrower owes money.")
        if name.endswith("pdf")
        else make_docx(["Xylograph borrower owes money."])
    )
    doc_id = upload(client, name, content).json()["document_id"]
    assert files_holding("Xylograph")

    assert client.delete(f"/api/documents/{doc_id}").status_code == 204
    assert files_holding("Xylograph") == []
    assert files_holding("deleteme") == []
    # The other document is untouched, and the index still takes new ones.
    assert upload(client).status_code == 201
    query = {"query": "Keepsake terms stay", "document_ids": [kept]}
    assert client.post("/api/query", json=query).json()["sources"]


def test_an_older_collection_does_not_hold_back_the_scrub(client, upload):
    """Deployments of the earlier version still have its collection in the database."""
    from langchain_chroma import Chroma

    processor = dependencies.get_document_processor()
    old = Chroma(
        collection_name="loandoc_chunks",
        embedding_function=processor.get_vectorstore().embeddings,
        persist_directory=str(settings.chroma_db_path_abs),
    )
    old.add_texts(["An older chunk."])
    try:
        doc_id = upload(client, "a.pdf", make_pdf("Vexillum mortgage deed.")).json()["document_id"]
        assert client.delete(f"/api/documents/{doc_id}").status_code == 204
        assert files_holding("Vexillum") == []
    finally:
        old.delete_collection()


def test_failed_upload_text_leaves_the_disk(client, upload, monkeypatch):
    def fail(*_):
        raise RuntimeError("disk full")

    monkeypatch.setattr(dependencies.get_document_processor(), "_save_meta", fail)
    resp = upload(client, "a.pdf", make_pdf("Quixotry collateral clause."))
    assert resp.status_code == 500
    assert files_holding("Quixotry") == []


def test_failed_scrub_can_be_retried(client, upload, monkeypatch):
    doc_id = upload(client, "a.pdf", make_pdf("Zymurgy guarantor.")).json()["document_id"]
    with monkeypatch.context() as patch:
        patch.setattr(document_processor, "SCRUB_SCRIPT", Path("missing.py"))
        assert client.delete(f"/api/documents/{doc_id}").status_code == 500
    assert client.get("/api/documents").json()["total"] == 1
    assert client.delete(f"/api/documents/{doc_id}").status_code == 204
    assert files_holding("Zymurgy") == []


def test_body_limit_is_small_except_for_uploads(client, anonymous):
    big = b"[" + b"[]," * 100_000 + b"[]]"
    for path in ("/api/auth/login", "/api/query"):
        resp = anonymous.post(path, content=big, headers={"content-type": "application/json"})
        assert resp.status_code == 413
    # The longest valid question still fits.
    history = [{"role": "user", "content": "é" * 4000}] * 10
    assert client.post("/api/query", json={"query": "hi", "history": history}).status_code == 200


def test_validation_errors_do_not_echo_the_input(anonymous):
    resp = anonymous.post("/api/auth/register", json={"email": "a@b.co", "password": "hunter2"})
    assert resp.status_code == 422
    assert "hunter2" not in resp.text
    [error] = resp.json()["detail"]
    assert set(error) == {"loc", "msg", "type"} and error["loc"] == ["body", "password"]


def test_busy_processor_is_refused_and_not_counted(client, upload, monkeypatch):
    processor = dependencies.get_document_processor()
    monkeypatch.setattr(document_processor, "UPLOAD_WAIT_SECONDS", 0.05)
    monkeypatch.setattr(settings, "uploads_per_hour", 1)
    assert processor._upload_slot.acquire(blocking=False)
    try:
        resp = upload(client)
        assert resp.status_code == 503
        assert "busy" in resp.json()["detail"]
        assert dependencies.upload_limiter._hits == {}
    finally:
        processor._upload_slot.release()
    assert upload(client).status_code == 201


def shared_resources_pdf(pages: int, image_bytes: int) -> bytes:
    """Scanned pages that all share one list of every page's image."""
    writer = PdfWriter()
    images = {}
    for i in range(pages):
        image = DecodedStreamObject()
        image.set_data(bytes([i % 256]) * image_bytes)
        image.update({
            NameObject("/Type"): NameObject("/XObject"),
            NameObject("/Subtype"): NameObject("/Image"),
            NameObject("/Width"): NumberObject(1),
            NameObject("/Height"): NumberObject(1),
            NameObject("/ColorSpace"): NameObject("/DeviceGray"),
            NameObject("/BitsPerComponent"): NumberObject(8),
        })
        images[NameObject(f"/Im{i}")] = writer._add_object(image)
    shared = writer._add_object(
        DictionaryObject({NameObject("/XObject"): DictionaryObject(images)})
    )
    for i in range(pages):
        page = writer.add_blank_page(612, 792)
        stream = DecodedStreamObject()
        stream.set_data(f"q 612 0 0 792 0 0 cm /Im{i} Do Q".encode())
        page[NameObject("/Resources")] = shared
        page[NameObject("/Contents")] = writer._add_object(stream)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def test_each_ocr_page_carries_only_its_own_image(client, upload, gemini):
    import base64

    resp = upload(client, "s.pdf", shared_resources_pdf(6, 50_000))
    assert resp.status_code == 201
    assert len(gemini.calls) == 6
    for _, messages in gemini.calls:
        pdf = base64.b64decode(messages[0].content[1]["data"])
        assert 50_000 < len(pdf) < 60_000
        [page] = PdfReader(io.BytesIO(pdf)).pages
        assert len(page["/Resources"]["/XObject"]) == 1


def test_oversized_page_is_refused(client, upload, gemini, monkeypatch):
    monkeypatch.setattr(document_processor, "MAX_PAGE_BYTES", 40_000)
    resp = upload(client, "s.pdf", shared_resources_pdf(2, 50_000))
    assert resp.status_code == 422
    assert "too large to read" in resp.json()["detail"]
    assert gemini.calls == []


@pytest.mark.parametrize("member, size", [("word/media/a.bin", 101), ("word/extra.xml", 21)])
def test_docx_that_unpacks_too_large_is_refused(client, upload, member, size):
    buffer = io.BytesIO(make_docx(["Terms."]))
    with zipfile.ZipFile(buffer, "a", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(member, b"0" * (size * 1024 * 1024))
    resp = upload(client, "bomb.docx", buffer.getvalue())
    assert resp.status_code == 422
    assert "too large once unpacked" in resp.json()["detail"]


def test_document_with_too_much_text_is_refused(client, upload, monkeypatch):
    monkeypatch.setattr(document_processor, "MAX_CHUNKS", 1)
    resp = upload(client, "a.docx", make_docx(["Loan terms. " * 200]))
    assert resp.status_code == 422
    assert "too much text" in resp.json()["detail"]


def test_docx_with_too_many_elements_is_refused(client, upload, monkeypatch):
    monkeypatch.setattr(document_processor, "MAX_DOCX_TAGS", 100)
    resp = upload(client, "a.docx", make_docx(["Terms."] * 100))
    assert resp.status_code == 422
    assert "too large once unpacked" in resp.json()["detail"]


# ── Sign-in under load ─────────────────────────────────────────────────────────

def login(client, email="who@example.com", password="wrong password", **kwargs):
    return client.post("/api/auth/login", json={"email": email, "password": password}, **kwargs)


def test_busy_hashing_is_refused_and_not_counted(anonymous, monkeypatch):
    monkeypatch.setattr(auth_service, "HASH_WAIT_SECONDS", 0.05)
    slots = auth_service._hash_slots
    slots.acquire()
    slots.acquire()
    try:
        assert login(anonymous).status_code == 503
        resp = anonymous.post(
            "/api/auth/register", json={"email": "busy@example.com", "password": PASSWORD}
        )
        assert resp.status_code == 503
        assert dependencies.failed_login_limiter._hits == {}
        assert dependencies.signup_limiter._hits == {}
    finally:
        slots.release()
        slots.release()


def test_sign_ins_are_limited_per_address(anonymous, monkeypatch):
    monkeypatch.setenv("RENDER", "true")

    def attempt(n, address, forged="1.2.3.4"):
        headers = {"cf-connecting-ip": address, "x-forwarded-for": forged}
        return login(anonymous, f"u{n}@example.com", headers=headers).status_code

    assert [attempt(n, "203.0.113.5") for n in range(30)] == [401] * 30
    assert attempt(30, "203.0.113.5", forged="9.9.9.9") == 429
    assert attempt(31, "203.0.113.6") == 401


def test_wrong_codes_do_not_use_up_sign_ups(anonymous, monkeypatch):
    monkeypatch.setenv("RENDER", "true")
    monkeypatch.setattr(settings, "signup_code", "open-sesame")

    def register(code, address, email="new@example.com"):
        return anonymous.post(
            "/api/auth/register",
            json={"email": email, "password": PASSWORD, "signup_code": code},
            headers={"cf-connecting-ip": address},
        ).status_code

    codes = [register("nope", "203.0.113.5") for _ in range(40)]
    assert codes == [403] * 10 + [429] * 30
    assert register("open-sesame", "203.0.113.5") == 429
    assert register("open-sesame", "203.0.113.9") == 201


def test_expired_keys_are_swept(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(time, "monotonic", lambda: now[0])
    limiter = RateLimiter(5, 60)
    for n in range(100):
        limiter.allow(f"key{n}")
    now[0] += 61
    limiter.allow("fresh")
    assert list(limiter._hits) == ["fresh"]


def test_health_does_not_need_the_thread_pool():
    from app.api.routes import health_check
    import inspect

    assert inspect.iscoroutinefunction(health_check)


def test_health_reports_a_broken_store(anonymous, monkeypatch):
    from app.api import routes

    monkeypatch.setattr(routes, "_health_check", None)
    monkeypatch.setattr(dependencies.get_rag_service(), "is_healthy", lambda: False)
    assert anonymous.get("/api/health").json()["status"] == "degraded"
    routes._health_check = None


# ── Gemini client ──────────────────────────────────────────────────────────────

def test_embedding_calls_time_out(monkeypatch):
    from langchain_google_genai import GoogleGenerativeAIEmbeddings

    # A server that accepts the connection and never answers.
    server = socket.create_server(("127.0.0.1", 0))
    real_options = llm.HttpOptions
    url = f"http://127.0.0.1:{server.getsockname()[1]}"
    monkeypatch.setattr(llm, "GoogleGenerativeAIEmbeddings", GoogleGenerativeAIEmbeddings)
    monkeypatch.setattr(llm, "HttpOptions", lambda **kw: real_options(base_url=url, **kw))
    monkeypatch.setattr(llm, "EMBEDDING_TIMEOUT_SECONDS", 1)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    failures = []

    def call():
        try:
            llm.build_embeddings().embed_query("hello")
        except llm.LLMUnavailableError as exc:
            failures.append(exc)

    worker = threading.Thread(target=call, daemon=True)
    worker.start()
    worker.join(15)
    server.close()
    assert not worker.is_alive() and failures


def test_cut_off_reply_is_not_used(client, upload, monkeypatch, gemini):
    from langchain_core.messages import AIMessage

    upload(client)

    def cut_off(self, messages):
        return AIMessage(content="Half an ans", response_metadata={"finish_reason": "MAX_TOKENS"})

    monkeypatch.setattr("app.tests.fakes.FakeChatModel.invoke", cut_off)
    resp = client.post("/api/query", json={"query": "Sample loan"})
    assert resp.status_code == 503
    assert "length limit" in resp.json()["detail"]


def test_model_failure_logs_no_message(client, upload, gemini, caplog):
    upload(client)

    def fail(messages):
        error = RuntimeError("secret document words")
        error.code = 429
        raise error

    gemini.reply = fail
    assert client.post("/api/query", json={"query": "Sample loan"}).status_code == 503
    assert "RuntimeError (status 429)" in caplog.text
    assert "secret document words" not in caplog.text


def quota_error():
    error = RuntimeError("quota")
    error.__cause__ = RuntimeError("quota")
    error.__cause__.code = 429
    return error


def test_question_over_quota_says_so_at_once(client, upload, gemini, monkeypatch):
    upload(client)
    monkeypatch.setattr(llm.time, "sleep", lambda _: pytest.fail("questions must not wait"))

    def fail(messages):
        raise quota_error()

    gemini.reply = fail
    resp = client.post("/api/query", json={"query": "Sample loan"})
    assert resp.status_code == 503
    assert "usage limit" in resp.json()["detail"]


def test_upload_waits_for_quota(client, upload, gemini, monkeypatch):
    waits, embed_failures, page_failures = [], [1, 1], [1, 1]
    monkeypatch.setattr(llm.time, "sleep", waits.append)
    embed = WordEmbeddings.embed_documents

    def limited_embed(self, texts):
        if embed_failures:
            embed_failures.pop()
            raise quota_error()
        return embed(self, texts)

    def limited_reply(messages):
        if page_failures:  # one for each model
            page_failures.pop()
            raise quota_error()
        return "Scanned terms."

    monkeypatch.setattr(WordEmbeddings, "embed_documents", limited_embed)
    gemini.reply = limited_reply
    assert upload(client, "scan.pdf", make_pdf(None)).status_code == 201
    assert waits == [llm.QUOTA_WAIT_SECONDS] * 3
