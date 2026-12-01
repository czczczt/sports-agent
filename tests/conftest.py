import asyncio
import os
import secrets
import subprocess
import sys
import uuid
from pathlib import Path

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict

os.environ.setdefault(
    "DATABASE_URL", "postgresql://stage0_disabled@127.0.0.1:1/stage0_disabled"
)

os.environ.setdefault("AUTH_SECRET_KEY", "test-only-secret-key-0123456789abcdef")
os.environ.setdefault("COOKIE_SECURE", "false")

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def postgres_url():
    admin_url = os.environ.get("TEST_POSTGRES_ADMIN_URL")
    if not admin_url:
        pytest.skip(
            "TEST_POSTGRES_ADMIN_URL must point to a disposable PostgreSQL test server"
        )
    database = "stage0_" + uuid.uuid4().hex
    with psycopg.connect(admin_url, autocommit=True) as connection:
        connection.execute(
            sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database))
        )
    params = conninfo_to_dict(admin_url)
    params["dbname"] = database
    # SQLAlchemy and settings require URL syntax rather than libpq keyword DSNs.
    from sqlalchemy.engine import URL

    url = URL.create(
        "postgresql",
        username=params.get("user"),
        password=params.get("password"),
        host=params.get("host"),
        port=int(params.get("port", 5432)),
        database=database,
    )
    try:
        yield url.render_as_string(hide_password=False)
    finally:
        with psycopg.connect(admin_url, autocommit=True) as connection:
            connection.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname=%s",
                (database,),
            )
            connection.execute(
                sql.SQL("DROP DATABASE {}").format(sql.Identifier(database))
            )


def alembic(url, revision="head", action=None):
    environment = os.environ | {"DATABASE_URL": url}
    action = action or ("downgrade" if revision == "base" else "upgrade")
    subprocess.run(
        [sys.executable, "-m", "alembic", action, revision],
        cwd=ROOT,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
    )


@pytest.fixture
def migrated_url(postgres_url):
    alembic(postgres_url)
    return postgres_url


SEED_SQL = """
INSERT INTO source(id, name, base_url, platform) VALUES (1, 'test', 'https://example.test', 'test');
INSERT INTO competition(id, source_id, external_id, code, name, date_begin, date_end, location, sport_type, fetched_at)
  VALUES (1, 1, 'e1', 'e1', 'Test event', '2026-11-01', '2026-11-01', 'Test city', 'run', '2026-11-02 10:20:30+00');
INSERT INTO race(id, competition_id, external_id, name, distance_km_raw, distance_m, distance_type, race_type,
                 place_by, is_final_protocol, total_count)
  VALUES (1, 1, 'r1', '10 km', 10, 10000, '10k', 'individual', 'chip', true, 3);
INSERT INTO athlete(id, display_name, name_key, gender, birth_year, city, region, club, starts_count, results_count,
                    created_at, first_name, last_name, middle_name, birth_date)
  VALUES (1, 'Фёдоров Иван', 'иван федоров', 'M', 1990, 'city', 'region', 'club', 1, 1, '2026-11-02 10:20:30+00',
          'Иван', 'Фёдоров', 'Иванович', '1990-05-15'),
         (2, 'Иванова Анна', 'анна иванова', 'F', 1991, NULL, NULL, NULL, 1, 1, '2026-11-02 10:20:30+00',
          'Анна', 'Иванова', 'Петровна', '1991-06-17');
INSERT INTO result(id, race_id, bib, full_name_raw, gender, birth_year, status, position, position_gender,
                   chip_time_s, gun_time_s)
  VALUES (1, 1, 'A-7', 'Фёдоров Иван', 'M', 1990, 'FIN', 1, 1, 2400, 2403),
         (2, 1, NULL, 'Иванова Анна', 'F', 1991, 'FIN', 2, 1, 2500, 2504),
         (3, 1, '003', 'Other Runner', 'M', 1980, 'FIN', 3, 2, 2600, 2605);
INSERT INTO result_athlete(result_id, athlete_id) VALUES (1, 1), (2, 2);
INSERT INTO rating_norm(year, distance_class, gender, value, unit) VALUES (2026, '10k', 'M', 2300, 's');
INSERT INTO rating_score(result_id, formula_version, points, reason, breakdown_json)
  VALUES (1, 'run-v1', 123.456, NULL, '{"original":true}');
INSERT INTO rating_entry(sport, period_type, period_start, period_end, athlete_id, formula_version, points,
                         best_points, starts_count, rank)
  VALUES ('run', 'rolling', '2025-11-19', '2026-11-19', 1, 'run-v1', 123.456, 123.456, 1, 7),
         ('run', 'rolling', '2025-11-19', '2026-11-19', 2, 'run-v1', 87.125, 87.125, 1, 3);
"""

IDENTITY_TABLES = ("source", "competition", "race", "athlete", "result")


@pytest.fixture
def imported_url(migrated_url):
    with psycopg.connect(migrated_url) as connection:
        connection.execute(SEED_SQL)
        for table in IDENTITY_TABLES:
            connection.execute(
                sql.SQL("SELECT setval(pg_get_serial_sequence(%s, 'id'), (SELECT max(id) FROM {}))").format(
                    sql.Identifier(table)
                ),
                (table,),
            )
    return migrated_url


def seed_users(url):
    from argon2 import PasswordHasher

    hasher = PasswordHasher(time_cost=1, memory_cost=1024, parallelism=1)
    with psycopg.connect(url) as connection:
        for username, role, display in (
            ("user", "user", "Пользователь"),
            ("admin", "admin", "Администратор"),
            ("captain", "captain", "Капитан"),
        ):
            connection.execute(
                "INSERT INTO app_user(username,email,password_hash,role,status,display_name) VALUES(%s,%s,%s,%s,'active',%s)",
                (
                    username,
                    username + "@example.test",
                    hasher.hash(username),
                    role,
                    display,
                ),
            )
        connection.execute(
            "INSERT INTO captain_sport (user_id, sport) SELECT id, 'run' FROM app_user WHERE username = 'captain' ON CONFLICT DO NOTHING"
        )


@pytest.fixture
def client(imported_url, monkeypatch):
    import importlib

    from fastapi.testclient import TestClient

    main = importlib.import_module("app.main")
    monkeypatch.setattr(main, "DATABASE_URL", imported_url)
    seed_users(imported_url)
    with TestClient(main.app) as value:
        yield value


@pytest.fixture
def empty_client(migrated_url, monkeypatch):
    import importlib

    from fastapi.testclient import TestClient

    main = importlib.import_module("app.main")
    monkeypatch.setattr(main, "DATABASE_URL", migrated_url)
    seed_users(migrated_url)
    with TestClient(main.app) as value:
        yield value


def cookie_headers(sid, csrf):
    return {"Cookie": f"sid={sid}; csrf_token={csrf}", "X-CSRF-Token": csrf}


def issue_session_headers(url, username, last_seen_ago="0 seconds", absolute_in="30 days"):
    from app.config import AUTH_SECRET_KEY
    from app.modules.auth.session_policy import hash_session_token, new_session_token

    sid = new_session_token()
    with psycopg.connect(url) as connection:
        row = connection.execute(
            """
            INSERT INTO auth_session (user_id, token_hash, last_seen_at, absolute_expires_at)
            SELECT id, %s, now() - %s::interval, now() + %s::interval FROM app_user WHERE username = %s
            RETURNING public_id
            """,
            (hash_session_token(sid, AUTH_SECRET_KEY), last_seen_ago, absolute_in, username),
        ).fetchone()
    assert row, username
    headers = cookie_headers(sid, secrets.token_urlsafe(32))
    headers["X-Session-Public-Id"] = str(row[0])
    return headers


@pytest.fixture
def session_headers(client, imported_url):
    def issue(username="user", **kwargs):
        headers = issue_session_headers(imported_url, username, **kwargs)
        headers.pop("X-Session-Public-Id")
        return headers

    return issue


@pytest.fixture
def auth_headers(client):
    def login(username="user"):
        client.cookies.clear()
        response = client.post(
            "/api/auth/login", json={"username": username, "password": username}
        )
        assert response.status_code == 200, response.text
        headers = cookie_headers(client.cookies.get("sid"), client.cookies.get("csrf_token"))
        client.cookies.clear()
        return headers

    return login


@pytest.fixture
def pilot_client(migrated_url, monkeypatch):
    from fastapi.testclient import TestClient

    import app.main as main
    import app.modules.runs.service as service

    monkeypatch.setattr(main, 'DATABASE_URL', migrated_url)
    monkeypatch.setattr(service, 'DATABASE_URL', migrated_url)
    seed_users(migrated_url)
    with psycopg.connect(migrated_url) as conn:
        conn.execute("INSERT INTO source(name,base_url,platform) VALUES ('russiarunning','https://russiarunning.com','russiarunning') ON CONFLICT(name) DO NOTHING")
    with TestClient(main.app) as client:
        def attach_csrf(request):
            if request.method not in ("GET", "HEAD", "OPTIONS"):
                csrf = client.cookies.get("csrf_token")
                if csrf and "x-csrf-token" not in request.headers:
                    request.headers["X-CSRF-Token"] = csrf

        client.event_hooks["request"].append(attach_csrf)
        yield client


@pytest.fixture(autouse=True)
def _reset_login_limiter():
    from app.api.auth import LOGIN_LIMITER

    LOGIN_LIMITER.reset()
    yield
    LOGIN_LIMITER.reset()
