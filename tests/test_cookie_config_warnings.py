import pytest

from app.config import cookie_config_warnings


@pytest.mark.parametrize(
    ("url", "secure", "expected"),
    [
        ("https://sport.example.com", False, 1),
        ("https://sport.example.com", True, 0),
        ("http://sport.example.com", True, 1),
        ("http://sport.example.com", False, 0),
        ("http://localhost:8000", True, 0),
        ("http://127.0.0.1:8000", True, 0),
        ("http://[::1]:8000", True, 0),
        ("http://localhost:8000", False, 0),
    ],
)
def test_cookie_config_warnings(url, secure, expected):
    assert len(cookie_config_warnings(url, secure)) == expected


def test_lifespan_logs_warning_without_crashing(monkeypatch, caplog):
    import logging

    from fastapi.testclient import TestClient

    import app.main as main

    monkeypatch.setattr(main, "FRONTEND_BASE_URL", "https://sport.example.com")
    monkeypatch.setattr(main, "COOKIE_SECURE", False)
    with caplog.at_level(logging.WARNING, logger="app.main"):
        with TestClient(main.app):
            pass
    assert any("COOKIE_SECURE=false" in r.getMessage() for r in caplog.records)
