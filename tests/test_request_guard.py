from types import SimpleNamespace

import pytest

from app.modules.auth.request_guard import (
    FailureRateLimiter,
    build_allowed_origins,
    client_ip,
    is_origin_allowed,
    parse_networks,
)
from tests.test_sessions_http import client, fake  # noqa: F401

ALLOWED = build_allowed_origins("https://sport.example.ru/", "http://localhost:5173, https://alt.example.ru")


def test_allowed_origins_built_from_base_url_and_extra():
    assert ALLOWED == {"https://sport.example.ru", "http://localhost:5173", "https://alt.example.ru"}


@pytest.mark.parametrize(
    ("headers", "expected"),
    [
        ({}, True),
        ({"origin": "https://sport.example.ru"}, True),
        ({"origin": "HTTPS://Sport.Example.ru"}, True),
        ({"origin": "https://evil.example"}, False),
        ({"origin": "null"}, False),
        ({"origin": "https://evil.example", "referer": "https://sport.example.ru/x"}, False),
        ({"referer": "https://sport.example.ru/login"}, True),
        ({"referer": "https://evil.example/login"}, False),
        ({"referer": "garbage"}, False),
    ],
)
def test_is_origin_allowed(headers, expected):
    assert is_origin_allowed(headers, ALLOWED) is expected


def _request(peer, forwarded=None):
    headers = {"x-forwarded-for": forwarded} if forwarded else {}
    return SimpleNamespace(client=SimpleNamespace(host=peer), headers=headers)


def test_client_ip_ignores_forwarded_header_from_untrusted_peer():
    trusted = parse_networks("172.16.0.0/12")
    assert client_ip(_request("203.0.113.9", "1.2.3.4"), trusted) == "203.0.113.9"
    assert client_ip(_request("203.0.113.9", "1.2.3.4"), ()) == "203.0.113.9"


def test_client_ip_takes_last_untrusted_hop_from_trusted_proxy():
    trusted = parse_networks("172.16.0.0/12")
    assert client_ip(_request("172.18.0.5", "198.51.100.7"), trusted) == "198.51.100.7"
    assert client_ip(_request("172.18.0.5", "6.6.6.6, 198.51.100.7"), trusted) == "198.51.100.7"
    assert client_ip(_request("172.18.0.5"), trusted) == "172.18.0.5"


def test_rate_limiter_blocks_after_max_failures_and_expires():
    now = [1000.0]
    limiter = FailureRateLimiter(3, 60, clock=lambda: now[0])
    for _ in range(3):
        assert limiter.acquire("ip") == 0
    assert limiter.acquire("ip") == 61
    assert limiter.acquire("other") == 0
    now[0] += 61
    assert limiter.acquire("ip") == 0


def test_rate_limiter_reserves_slots_before_outcome_is_known():
    limiter = FailureRateLimiter(2, 60)
    results = [limiter.acquire("ip") for _ in range(5)]
    assert results[:2] == [0, 0]
    assert all(value > 0 for value in results[2:])


def test_rate_limiter_release_frees_slot():
    limiter = FailureRateLimiter(1, 60)
    assert limiter.acquire("ip") == 0
    limiter.release("ip")
    assert limiter.acquire("ip") == 0


def test_rate_limiter_state_is_bounded():
    limiter = FailureRateLimiter(1, 60, max_keys=3)
    for index in range(10):
        limiter.acquire(f"ip{index}")
    assert len(limiter._failures) <= 3


def test_client_ip_buckets_ipv6_by_64_prefix():
    trusted = parse_networks("")
    first = client_ip(_request("2001:db8:1:2::1"), trusted)
    second = client_ip(_request("2001:db8:1:2:ffff::9"), trusted)
    assert first == second == "2001:db8:1:2::/64"


def test_login_rejected_for_foreign_origin_and_allowed_without_origin(client, monkeypatch):  # noqa: F811
    import app.api.auth as auth

    monkeypatch.setattr(auth, "_ALLOWED_ORIGINS", ALLOWED)
    body = {"username": "nobody", "password": "x"}
    for path in ("/api/auth/login", "/api/auth/register", "/api/auth/password-reset-request", "/api/auth/password-reset"):
        denied = client.post(path, json={}, headers={"Origin": "https://evil.example"})
        assert denied.status_code == 403, path
        assert "Origin" in denied.json()["detail"]
    assert client.post("/api/auth/login", json=body, headers={"Origin": "https://sport.example.ru"}).status_code == 401
    assert client.post("/api/auth/login", json=body).status_code == 401
    assert client.post("/api/auth/login", json=body, headers={"Referer": "https://evil.example/"}).status_code == 403


def test_login_returns_429_with_retry_after_after_too_many_failures(client, monkeypatch):  # noqa: F811
    import app.api.auth as auth

    monkeypatch.setattr(auth, "LOGIN_LIMITER", FailureRateLimiter(2, 600))
    body = {"username": "nobody", "password": "x"}
    assert client.post("/api/auth/login", json=body).status_code == 401
    assert client.post("/api/auth/login", json=body).status_code == 401
    blocked = client.post("/api/auth/login", json=body)
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) > 0


def test_successful_logins_do_not_consume_ip_budget(client, fake, monkeypatch):  # noqa: F811
    import app.api.auth as auth

    monkeypatch.setattr(auth, "LOGIN_LIMITER", FailureRateLimiter(1, 600))
    fake.add_user("user")
    for _ in range(3):
        assert client.post("/api/auth/login", json={"username": "user", "password": "user"}).status_code == 200
