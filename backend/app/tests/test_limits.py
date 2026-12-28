"""Memory, size and busy limits, and that deleted text leaves the disk."""
import io
import json
import threading
import time
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from langchain_core.messages import HumanMessage

from app.core import dependencies
from app.core.config import settings
from app.core.rate_limit import RateLimiter
from app.services import auth_service, document_processor, llm
from app.tests.conftest import PASSWORD
from app.tests.fakes import make_docx, make_pdf

# Kept from before conftest.py swaps in the fake.
REAL_BUILD_CHAT_MODEL = llm.build_chat_model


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


# ── Chat models ────────────────────────────────────────────────────────────────


def test_cut_off_reply_is_not_used(client, upload, monkeypatch, ai):
    from langchain_core.messages import AIMessage

    upload(client)

    def cut_off(self, messages):
        return AIMessage(content="Half an ans", response_metadata={"finish_reason": "MAX_TOKENS"})

    monkeypatch.setattr("app.tests.fakes.FakeChatModel.invoke", cut_off)
    resp = client.post("/api/query", json={"query": "Sample loan"})
    assert resp.status_code == 503
    assert "length limit" in resp.json()["detail"]


def test_model_failure_logs_no_message(client, upload, ai, caplog):
    upload(client)

    def fail(messages):
        error = RuntimeError("secret document words")
        error.code = 429
        raise error

    ai.reply = fail
    assert client.post("/api/query", json={"query": "Sample loan"}).status_code == 503
    assert "RuntimeError (status 429)" in caplog.text
    assert "secret document words" not in caplog.text


def quota_error():
    error = RuntimeError("quota")
    error.__cause__ = RuntimeError("quota")
    error.__cause__.code = 429
    return error


def test_question_over_quota_says_so(client, upload, ai):
    upload(client)

    def fail(messages):
        raise quota_error()

    ai.reply = fail
    resp = client.post("/api/query", json={"query": "Sample loan"})
    assert resp.status_code == 503
    assert "usage limit" in resp.json()["detail"]


@pytest.fixture()
def groq_stub(monkeypatch):
    """A local server in place of Groq. Set .status and .body, and read .requests."""

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            size = int(self.headers["Content-Length"])
            stub.requests.append(json.loads(self.rfile.read(size)))
            body = json.dumps(stub.body).encode()
            self.send_response(stub.status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Retry-After", "30")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass

    stub = HTTPServer(("127.0.0.1", 0), Handler)
    stub.requests = []
    threading.Thread(target=stub.serve_forever, daemon=True).start()
    monkeypatch.setenv("GROQ_API_BASE", f"http://127.0.0.1:{stub.server_port}")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setattr(settings, "groq_api_key", "test-key")
    monkeypatch.setattr(settings, "answer_model", "openai/gpt-oss-120b")
    monkeypatch.setattr(settings, "backup_model", "openai/gpt-oss-20b")
    monkeypatch.setattr(llm, "build_chat_model", REAL_BUILD_CHAT_MODEL)
    yield stub
    stub.shutdown()
    stub.server_close()


def groq_reply(text, finish_reason="stop"):
    message = {"role": "assistant", "content": text, "reasoning": "Private thoughts."}
    return {
        "id": "1", "object": "chat.completion", "created": 1, "model": "m",
        "choices": [{"index": 0, "message": message, "finish_reason": finish_reason}],
        "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
    }


def test_groq_client(groq_stub):
    groq_stub.status, groq_stub.body = 200, groq_reply("7.25%")
    assert llm.LLMClient().generate([HumanMessage("Rate?")]) == ("7.25%", "openai/gpt-oss-120b")
    [request] = groq_stub.requests
    assert request["reasoning_effort"] == "low"

    groq_stub.body = groq_reply("7.2", "length")
    with pytest.raises(llm.LLMUnavailableError, match="length limit"):
        llm.LLMClient().generate([HumanMessage("Rate?")])


def test_groq_quota_does_not_wait(groq_stub):
    groq_stub.status, groq_stub.body = 429, {"error": {"message": "slow down"}}
    started = time.monotonic()
    with pytest.raises(llm.LLMUnavailableError, match="usage limit"):
        llm.LLMClient().generate([HumanMessage("Rate?")])
    assert time.monotonic() - started < 10
    assert len(groq_stub.requests) == 2  # one for each model


@pytest.mark.parametrize("model, key", [("openai/x", "GROQ_API_KEY"), ("gemini-x", "GOOGLE_API_KEY")])
def test_missing_key_is_named(monkeypatch, model, key):
    monkeypatch.setattr(settings, "groq_api_key", "")
    monkeypatch.setattr(settings, "google_api_key", "")
    with pytest.raises(ValueError, match=key):
        REAL_BUILD_CHAT_MODEL(model)


def test_long_history_is_cut_to_the_newest(client, upload, ai):
    upload(client)
    history = [{"role": "user", "content": letter * 3000} for letter in "abc"]
    client.post("/api/query", json={"query": "Sample loan", "history": history})
    _, final = ai.calls[-1]
    assert [m.content[0] for m in final[1:-1]] == ["b", "c"]
