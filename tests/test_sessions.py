"""Серверные сессии на реальном PostgreSQL: гашение сессий, очистка, схема."""

from datetime import UTC, datetime

import psycopg
import pytest

from app.services.privacy_service import purge_stale_auth_sessions


def active_sessions(url, username):
    with psycopg.connect(url) as connection:
        return connection.execute(
            """
            SELECT count(*) FROM auth_session s JOIN app_user u ON u.id = s.user_id
            WHERE u.username = %s AND s.revoked_at IS NULL
            """,
            (username,),
        ).fetchone()[0]


def user_id(url, username):
    with psycopg.connect(url) as connection:
        return connection.execute("SELECT id FROM app_user WHERE username = %s", (username,)).fetchone()[0]


def test_login_stores_only_hash_of_token(client, imported_url):
    response = client.post("/api/auth/login", json={"username": "user", "password": "user"})
    sid = client.cookies.get("sid")
    with psycopg.connect(imported_url) as connection:
        hashes = [row[0] for row in connection.execute("SELECT token_hash FROM auth_session")]
    assert response.status_code == 200
    assert len(hashes) == 1
    assert sid not in hashes[0]


def test_password_reset_revokes_all_sessions(client, imported_url, session_headers):
    from app.core.email import SENT_EMAILS

    session_headers("user")
    session_headers("user")
    assert active_sessions(imported_url, "user") == 2
    SENT_EMAILS.clear()
    client.post("/api/auth/password-reset-request", json={"email": "user@example.test"})
    token = SENT_EMAILS[0]["token"]

    response = client.post("/api/auth/password-reset", json={"token": token, "new_password": "brand_new_password_456"})

    assert response.status_code == 200
    assert active_sessions(imported_url, "user") == 0


def test_admin_role_change_revokes_sessions(client, imported_url, session_headers):
    session_headers("user")
    admin = session_headers("admin")

    response = client.patch(
        f"/api/admin/users/{user_id(imported_url, 'user')}", json={"role": "captain"}, headers=admin
    )

    assert response.status_code == 200, response.text
    assert active_sessions(imported_url, "user") == 0
    assert active_sessions(imported_url, "admin") == 1


def test_admin_status_change_revokes_sessions(client, imported_url, session_headers):
    session_headers("user")
    admin = session_headers("admin")

    response = client.patch(
        f"/api/admin/users/{user_id(imported_url, 'user')}", json={"status": "blocked"}, headers=admin
    )

    assert response.status_code == 200, response.text
    assert active_sessions(imported_url, "user") == 0


def test_admin_patch_rejects_status_set_only_by_access_requests(client, imported_url, session_headers):
    session_headers("user")
    admin = session_headers("admin")

    response = client.patch(
        f"/api/admin/users/{user_id(imported_url, 'user')}", json={"status": "rejected"}, headers=admin
    )

    assert response.status_code == 422
    assert active_sessions(imported_url, "user") == 1


def test_admin_patch_without_role_or_status_change_keeps_sessions(client, imported_url, session_headers):
    session_headers("user")
    admin = session_headers("admin")

    client.patch(
        f"/api/admin/users/{user_id(imported_url, 'user')}",
        json={"role": "user", "status": "active", "display_name": "Новое имя"},
        headers=admin,
    )

    assert active_sessions(imported_url, "user") == 1


def test_access_request_rejection_revokes_sessions(client, imported_url, session_headers):
    session_headers("user")
    admin = session_headers("admin")

    response = client.post(
        f"/api/admin/access-requests/{user_id(imported_url, 'user')}/decision",
        json={"decision": "reject"},
        headers=admin,
    )

    assert response.status_code == 200, response.text
    assert active_sessions(imported_url, "user") == 0


def test_verify_queue_not_employee_revokes_linked_user_sessions(client, imported_url, session_headers):
    with psycopg.connect(imported_url) as connection:
        connection.execute("UPDATE app_user SET athlete_id = 1 WHERE username = 'user'")
    session_headers("user")
    admin = session_headers("admin")

    response = client.post("/api/admin/verify-queue/1/decision", json={"status": "not_employee"}, headers=admin)

    assert response.status_code == 200, response.text
    assert active_sessions(imported_url, "user") == 0


def test_admin_athlete_not_employee_revokes_linked_user_sessions(client, imported_url, session_headers):
    with psycopg.connect(imported_url) as connection:
        connection.execute("UPDATE app_user SET athlete_id = 1 WHERE username = 'user'")
    session_headers("user")
    admin = session_headers("admin")

    response = client.patch("/api/admin/athletes/1", json={"employee_status": "not_employee"}, headers=admin)

    assert response.status_code == 200, response.text
    assert active_sessions(imported_url, "user") == 0


def test_idle_and_absolute_expiry_enforced_by_database_rows(client, session_headers):
    idle = session_headers("user", last_seen_ago="13 hours")
    absolute = session_headers("user", absolute_in="-1 minute")
    fresh = session_headers("user")

    assert client.get("/api/auth/me", headers=idle).status_code == 401
    assert client.get("/api/auth/me", headers=absolute).status_code == 401
    assert client.get("/api/auth/me", headers=fresh).status_code == 200


def test_last_seen_is_written_at_most_every_five_minutes(client, imported_url, session_headers):
    recent = session_headers("user", last_seen_ago="1 minute")
    stale = session_headers("user", last_seen_ago="1 hour")
    response_recent = client.get("/api/auth/me", headers=recent)
    response_stale = client.get("/api/auth/me", headers=stale)

    with psycopg.connect(imported_url) as connection:
        ages = sorted(
            float(row[0])
            for row in connection.execute("SELECT extract(epoch FROM now() - last_seen_at) FROM auth_session")
        )
    assert "set-cookie" not in response_recent.headers
    assert any(c.startswith("sid=") for c in response_stale.headers.get_list("set-cookie"))
    assert ages[0] < 60
    assert 55 < ages[1] < 120


@pytest.mark.asyncio
async def test_purge_removes_only_long_expired_or_revoked_sessions(client, imported_url):
    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

    from app.core.database import async_postgres_url

    uid = user_id(imported_url, "user")
    cases = (
        ("-8 days", None),
        ("-1 day", None),
        ("10 days", "-8 days"),
        ("10 days", "-1 day"),
        ("10 days", None),
    )
    with psycopg.connect(imported_url) as connection:
        for index, (absolute, revoked) in enumerate(cases):
            connection.execute(
                """
                INSERT INTO auth_session (user_id, token_hash, absolute_expires_at, revoked_at)
                VALUES (%s, %s, now() + %s::interval, now() + %s::interval)
                """,
                (uid, f"hash-{index}", absolute, revoked),
            )
    engine = create_async_engine(async_postgres_url(imported_url))
    try:
        async with AsyncSession(engine) as session, session.begin():
            deleted = await purge_stale_auth_sessions(session, now=datetime.now(UTC))
    finally:
        await engine.dispose()

    assert deleted == 2
    with psycopg.connect(imported_url) as connection:
        left = {row[0] for row in connection.execute("SELECT token_hash FROM auth_session")}
    assert left == {"hash-1", "hash-3", "hash-4"}


def test_deleting_user_cascades_sessions(client, imported_url, session_headers):
    session_headers("user")
    with psycopg.connect(imported_url) as connection:
        connection.execute("DELETE FROM app_user WHERE username = 'user'")
        assert connection.execute("SELECT count(*) FROM auth_session").fetchone()[0] == 0


def test_revoked_token_table_is_gone(imported_url):
    with psycopg.connect(imported_url) as connection:
        assert connection.execute("SELECT to_regclass('revoked_token')").fetchone()[0] is None
        assert connection.execute("SELECT to_regclass('auth_session')").fetchone()[0] is not None


def test_migration_downgrade_restores_revoked_token(postgres_url):
    from tests.conftest import alembic

    alembic(postgres_url)
    alembic(postgres_url, "20261125_15", action="downgrade")
    with psycopg.connect(postgres_url) as connection:
        assert connection.execute("SELECT to_regclass('auth_session')").fetchone()[0] is None
        assert connection.execute("SELECT to_regclass('revoked_token')").fetchone()[0] is not None
    alembic(postgres_url)
