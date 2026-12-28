"""Accounts, sessions, and the wall between users."""
import pytest

from app.core.config import settings
from app.core.dependencies import get_auth_service
from app.tests.conftest import PASSWORD


@pytest.mark.parametrize(
    "method, path",
    [
        ("GET", "/api/documents"),
        ("POST", "/api/documents/upload"),
        ("DELETE", "/api/documents/some-id"),
        ("POST", "/api/query"),
        ("GET", "/api/auth/me"),
    ],
)
@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer made-up"}])
def test_private_endpoints_need_sign_in(anonymous, method, path, headers):
    assert anonymous.request(method, path, headers=headers).status_code == 401


def register(client, email, password=PASSWORD, **extra):
    return client.post(
        "/api/auth/register", json={"email": email, "password": password, **extra}
    )


def login(client, email, password=PASSWORD):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def test_register_login_logout(anonymous):
    assert register(anonymous, "Asha@Example.com").json()["user"] == {"email": "asha@example.com"}
    token = login(anonymous, " asha@example.COM ").json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert anonymous.get("/api/auth/me", headers=headers).json() == {"email": "asha@example.com"}
    assert anonymous.post("/api/auth/logout", headers=headers).status_code == 204
    assert anonymous.get("/api/auth/me", headers=headers).status_code == 401


def test_register_rejects_bad_input(anonymous):
    assert register(anonymous, "not-an-email").status_code == 422
    assert register(anonymous, "short@example.com", "short").status_code == 422
    assert register(anonymous, "twice@example.com").status_code == 201
    assert register(anonymous, "TWICE@example.com").status_code == 409


def test_wrong_password_and_unknown_email_look_the_same(anonymous):
    register(anonymous, "known@example.com")
    wrong = login(anonymous, "known@example.com", "wrong password")
    unknown = login(anonymous, "unknown@example.com", "wrong password")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_repeated_failures_block_that_email_only(anonymous):
    register(anonymous, "target@example.com")
    register(anonymous, "other@example.com")
    for _ in range(10):
        assert login(anonymous, "target@example.com", "wrong password").status_code == 401
    assert login(anonymous, "target@example.com").status_code == 429
    assert login(anonymous, "other@example.com").status_code == 200


def test_sign_up_code(anonymous, monkeypatch):
    assert anonymous.get("/api/auth/config").json() == {"signup_code_required": False}
    monkeypatch.setattr(settings, "signup_code", "open-sesame")
    assert anonymous.get("/api/auth/config").json() == {"signup_code_required": True}
    assert register(anonymous, "code@example.com").status_code == 403
    assert register(anonymous, "code@example.com", signup_code="nope").status_code == 403
    assert register(anonymous, "code@example.com", signup_code="open-sesame").status_code == 201


def test_sessions_expire(anonymous, monkeypatch):
    monkeypatch.setattr(settings, "session_days", 0)
    token = register(anonymous, "expired@example.com").json()["token"]
    resp = anonymous.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401


def test_password_reset_ends_sessions(anonymous):
    token = register(anonymous, "reset@example.com").json()["token"]
    assert get_auth_service().set_password("reset@example.com", "a brand new password")
    resp = anonymous.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401
    assert login(anonymous, "reset@example.com").status_code == 401
    assert login(anonymous, "reset@example.com", "a brand new password").status_code == 200


def test_users_cannot_touch_each_others_documents(sign_up, upload, gemini):
    owner, stranger = sign_up(), sign_up()
    doc_id = upload(owner).json()["document_id"]

    assert stranger.get("/api/documents").json() == {"documents": [], "total": 0}
    assert stranger.delete(f"/api/documents/{doc_id}").status_code == 404

    for scope in (None, [doc_id]):
        body = {"query": "Sample loan document text", "document_ids": scope}
        assert stranger.post("/api/query", json=body).json()["sources"] == []
    assert gemini.calls == []  # nothing of the owner's reached the model

    assert owner.post("/api/query", json={"query": "Sample loan document"}).json()["sources"]


def test_cors_allows_only_the_configured_site(anonymous):
    def allowed(origin):
        resp = anonymous.get("/api/health", headers={"Origin": origin})
        return resp.headers.get("access-control-allow-origin")

    assert allowed("https://app.example.com") == "https://app.example.com"
    assert allowed("https://evil.example") is None
