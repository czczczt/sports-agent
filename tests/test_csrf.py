from fastapi.testclient import TestClient

from app.api.auth import CSRF_COOKIE_NAME, CSRF_HEADER_NAME
from app.main import app


def test_csrf_cookie_blocks_unsafe_without_header():
    client = TestClient(app)
    client.cookies.set("auth_token", "dummy-jwt")
    client.cookies.set(CSRF_COOKIE_NAME, "csrf-secret")

    # Without X-CSRF-Token header, cookie-authenticated POST is rejected with 403
    resp = client.post("/api/auth/logout")
    assert resp.status_code == 403
    assert "CSRF" in resp.json()["detail"]

    # Mismatched X-CSRF-Token header is also rejected with 403
    resp_wrong = client.post("/api/auth/logout", headers={CSRF_HEADER_NAME: "wrong"})
    assert resp_wrong.status_code == 403


def test_csrf_exempt_paths_and_bearer_bypass_csrf():
    client = TestClient(app)
    client.cookies.set("auth_token", "dummy-jwt")
    client.cookies.set(CSRF_COOKIE_NAME, "csrf-secret")

    # Safe method GET is never blocked by CSRF middleware (auth fails later with 401/503 without DB, not 403 CSRF)
    resp_get = client.get("/health/live")
    assert resp_get.status_code == 200

    # Bearer header skips CSRF check (hits validation 422 on empty body rather than 403 CSRF)
    resp_bearer = client.post(
        "/api/reports",
        headers={"Authorization": "Bearer dummy-jwt"},
        json={},
    )
    assert resp_bearer.status_code != 403
