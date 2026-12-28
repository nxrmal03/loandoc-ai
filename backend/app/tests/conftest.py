"""
Shared fixtures. Storage goes to a temporary folder and the AI models are replaced by
offline fakes, so the tests need no API key and no network.
"""
import os
import tempfile
import uuid

# Settings are read on import, so these must be set before the app is imported.
_tmp = tempfile.TemporaryDirectory(prefix="loandoc_test_", ignore_cleanup_errors=True)
os.environ.update(
    CHROMA_DB_PATH=f"{_tmp.name}/chroma",
    UPLOAD_DIR=f"{_tmp.name}/uploads",
    DATABASE_PATH=f"{_tmp.name}/loandoc.db",
    ANSWER_MODEL="primary-model",
    BACKUP_MODEL="fallback-model",
    MIN_SIMILARITY="0.1",
    SIGNUP_CODE="",
    CORS_ORIGINS="https://app.example.com/",
)

import pytest
from fastapi.testclient import TestClient

from app.core import dependencies
from app.services import document_processor, llm
from app.tests.fakes import FakeAI, WordEmbeddings, make_pdf

PASSWORD = "correct horse battery"


@pytest.fixture(scope="session")
def _ai():
    return FakeAI()


@pytest.fixture(scope="session")
def app(_ai):
    patch = pytest.MonkeyPatch()
    patch.setattr(llm, "build_chat_model", _ai.model)
    patch.setattr(document_processor, "build_embeddings", WordEmbeddings)
    from main import app

    yield app
    patch.undo()


@pytest.fixture()
def ai(_ai):
    return _ai


@pytest.fixture(autouse=True)
def fresh_state(_ai):
    _ai.reset()
    for limiter in (
        dependencies.failed_login_limiter,
        dependencies.signup_limiter,
        dependencies.query_limiter,
        dependencies.upload_limiter,
        dependencies.ip_login_limiter,
        dependencies.ip_bad_code_limiter,
        dependencies.ip_signup_limiter,
    ):
        limiter.clear()


@pytest.fixture()
def anonymous(app):
    """A client that is not signed in."""
    return TestClient(app)


@pytest.fixture()
def sign_up(app):
    """Create a new account and return a client signed in to it."""

    def _sign_up() -> TestClient:
        client = TestClient(app)
        resp = client.post(
            "/api/auth/register",
            json={"email": f"{uuid.uuid4().hex}@example.com", "password": PASSWORD},
        )
        assert resp.status_code == 201, resp.text
        client.headers["Authorization"] = f"Bearer {resp.json()['token']}"
        return client

    return _sign_up


@pytest.fixture()
def client(sign_up):
    return sign_up()


@pytest.fixture()
def upload():
    def _upload(client, name="loan.pdf", content=None):
        return client.post(
            "/api/documents/upload",
            files={"file": (name, content or make_pdf("Sample loan document text."))},
        )

    return _upload
