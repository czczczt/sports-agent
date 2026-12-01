import asyncio
import os
import subprocess
import sys
from pathlib import Path

import pytest
from psycopg.conninfo import conninfo_to_dict
from uvicorn import Config

from app.config import Settings, normalize_postgres_url


def test_uvicorn_custom_factory_creates_selector_event_loop() -> None:
    config = Config("app.main:app", loop="app.core.database:postgres_event_loop_factory")
    factory = config.get_loop_factory()
    assert factory is not None
    loop = factory()
    try:
        assert isinstance(loop, asyncio.SelectorEventLoop)
    finally:
        loop.close()


@pytest.mark.parametrize("scheme", ["postgres", "postgresql", "postgresql+asyncpg"])
def test_postgres_url_compatible_with_sync_and_async_consumers(scheme):
    encoded = "user%40name:p%40ss%2Fword%25@127.0.0.1:5432/database?application_name=stage0%20test"
    url = f"{scheme}://{encoded}"
    config = Settings(_env_file=None, database_url=url, auth_secret_key="k" * 32)
    assert config.database_url == f"postgresql://{encoded}"
    parameters = conninfo_to_dict(config.database_url)
    assert parameters["user"] == "user@name"
    assert parameters["password"] == "p@ss/word%"
    assert parameters["application_name"] == "stage0 test"


def test_non_postgres_url_rejected():
    with pytest.raises(ValueError, match="must be a PostgreSQL URL"):
        normalize_postgres_url("sqlite:///running.db")


def test_standalone_parser_normalizes_environment_and_explicit_url(monkeypatch):
    from parser_running import db

    url = "postgresql+asyncpg://agent:p%40ss%2Fword@127.0.0.1/sports_agent"
    expected = url.replace("postgresql+asyncpg://", "postgresql://", 1)
    monkeypatch.setenv("DATABASE_URL", url)
    assert db.database_url() == expected
    received = []
    monkeypatch.setattr(db.psycopg, "connect", lambda dsn: received.append(dsn))
    db.connect(url)
    assert received == [expected]


def test_auth_secret_reads_dotenv_without_exposing_secret(tmp_path, monkeypatch):
    monkeypatch.delenv("AUTH_SECRET_KEY", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text(f"AUTH_SECRET_KEY={'k' * 40}\n", encoding="utf-8")
    config = Settings(_env_file=env_file, database_url="postgresql://localhost/test")
    assert config.auth_secret_key == "k" * 40
    assert "k" * 40 not in repr(config)


@pytest.mark.parametrize("value", [None, "", "   ", "x" * 31])
def test_auth_secret_required_and_long_enough(tmp_path, monkeypatch, value):
    monkeypatch.delenv("AUTH_SECRET_KEY", raising=False)
    kwargs = {} if value is None else {"auth_secret_key": value}
    with pytest.raises(ValueError, match="auth_secret_key|AUTH_SECRET_KEY"):
        Settings(_env_file=tmp_path / ".env", database_url="postgresql://localhost/test", **kwargs)


def test_app_import_fails_without_secret():
    env = {k: v for k, v in os.environ.items() if k != "AUTH_SECRET_KEY"}
    env["DATABASE_URL"] = "postgresql://u@127.0.0.1:1/x"
    result = subprocess.run(
        [sys.executable, "-c", "import app.config"],
        cwd=Path(__file__).resolve().parents[2],
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "auth_secret_key" in result.stderr
