"""Миграция 20261202_30: not_employee -> former + excluded_at, колонки view web_result, откат (PostgreSQL)."""

from datetime import UTC

import psycopg

from tests.conftest import alembic


def _seed_legacy(url):
    with psycopg.connect(url) as con:
        con.execute(
            "INSERT INTO athlete(id, display_name, name_key, employee_status, not_employee_since) VALUES"
            " (1, 'A', 'a', 'not_employee', '2026-10-01 12:00+00'),"
            " (2, 'B', 'b', 'not_employee', NULL),"
            " (3, 'C', 'c', 'confirmed', NULL)"
        )


def test_upgrade_maps_not_employee_to_former_and_excluded(postgres_url):
    alembic(postgres_url, "20261201_29")
    _seed_legacy(postgres_url)
    alembic(postgres_url)
    with psycopg.connect(postgres_url) as con:
        rows = con.execute(
            "SELECT id, employee_status, excluded_at, excluded_by FROM athlete ORDER BY id"
        ).fetchall()
        assert rows[0][1] == "former" and rows[0][2].astimezone(UTC).isoformat().startswith("2026-10-01T12:00")
        assert rows[1][1] == "former" and rows[1][2] is not None
        assert rows[2][1:] == ("confirmed", None, None)
        columns = [
            row[0]
            for row in con.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_name='web_result' ORDER BY ordinal_position"
            )
        ]
        assert {"place_gender", "age_group", "place_age_group", "splits"} <= set(columns)


def test_downgrade_restores_not_employee_and_view_then_upgrade_again(postgres_url):
    alembic(postgres_url, "20261201_29")
    _seed_legacy(postgres_url)
    alembic(postgres_url)
    alembic(postgres_url, "20261201_29", action="downgrade")
    with psycopg.connect(postgres_url) as con:
        statuses = [row[0] for row in con.execute("SELECT employee_status FROM athlete ORDER BY id")]
        assert statuses == ["not_employee", "not_employee", "confirmed"]
        assert con.execute("SELECT not_employee_since IS NOT NULL FROM athlete WHERE id=2").fetchone()[0]
        columns = {
            row[0]
            for row in con.execute("SELECT column_name FROM information_schema.columns WHERE table_name='web_result'")
        }
        assert "age_group" not in columns and "place_age_group" not in columns and "splits" in columns
        assert not con.execute(
            "SELECT 1 FROM information_schema.columns WHERE table_name='athlete' AND column_name='excluded_at'"
        ).fetchone()
    alembic(postgres_url)
    with psycopg.connect(postgres_url) as con:
        assert con.execute("SELECT employee_status FROM athlete WHERE id=1").fetchone()[0] == "former"


def test_full_roundtrip_base(postgres_url):
    alembic(postgres_url)
    alembic(postgres_url, "base")
    alembic(postgres_url)
