from fastapi.testclient import TestClient

from app.api.auth import CSRF_COOKIE_NAME, CSRF_HEADER_NAME, SESSION_COOKIE_NAME
from app.main import app


def _client_with_session_cookies():
    client = TestClient(app)
    client.cookies.set(SESSION_COOKIE_NAME, "dummy-session")
    client.cookies.set(CSRF_COOKIE_NAME, "csrf-secret")
    return client


def test_csrf_cookie_blocks_unsafe_without_header():
    client = _client_with_session_cookies()

    for method in ("post", "put", "patch", "delete"):
        resp = getattr(client, method)("/api/auth/logout")
        assert resp.status_code == 403, method
        assert "CSRF" in resp.json()["detail"]

    resp_wrong = client.post("/api/auth/logout", headers={CSRF_HEADER_NAME: "wrong"})
    assert resp_wrong.status_code == 403


def test_csrf_not_enforced_for_safe_methods_and_exempt_paths():
    client = _client_with_session_cookies()

    assert client.get("/health/live").status_code == 200
    for path in (
        "/api/auth/login",
        "/api/auth/register",
        "/api/auth/password-reset-request",
        "/api/auth/password-reset",
    ):
        assert client.post(path, json={}).status_code != 403, path


def test_bearer_header_no_longer_bypasses_csrf():
    client = _client_with_session_cookies()

    resp = client.post("/api/reports", headers={"Authorization": "Bearer dummy"}, json={})
    assert resp.status_code == 403


def test_unsafe_request_without_session_cookie_is_not_csrf_checked():
    client = TestClient(app)

    resp = client.post("/api/reports", json={})
    assert resp.status_code != 403
