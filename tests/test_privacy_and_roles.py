import asyncio
from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.services.privacy_service import (
    anonymize_non_employee_results,
    anonymize_overdue_not_employees,
    purge_expired_raw_records,
)


def test_athlete_summary_privacy_by_role(client, auth_headers):
    user_headers = auth_headers("user")
    resp_user = client.get("/api/athletes/1/summary", headers=user_headers)
    assert resp_user.status_code == 200, resp_user.text
    data_user = resp_user.json()["athlete"]
    assert data_user["birth_date"] is None
    assert data_user["middle_name"] is None
    assert data_user["city"] is None
    assert data_user["club"] is None
    assert data_user["birth_year"] == 1990
    assert "Фёдоров" in data_user["display_name"]

    admin_headers = auth_headers("admin")
    resp_admin = client.get("/api/athletes/1/summary", headers=admin_headers)
    assert resp_admin.status_code == 200, resp_admin.text
    data_admin = resp_admin.json()["athlete"]
    assert data_admin["birth_date"] == "1990-05-15"
    assert data_admin["middle_name"] == "Иванович"

    captain_headers = auth_headers("captain")
    resp_captain = client.get("/api/athletes/1/summary", headers=captain_headers)
    assert resp_captain.status_code == 200, resp_captain.text
    data_captain = resp_captain.json()["athlete"]
    assert data_captain["birth_date"] == "1990-05-15"
    assert data_captain["middle_name"] == "Иванович"


def test_athlete_search_privacy(client, auth_headers):
    headers = auth_headers("user")
    resp = client.get(
        "/api/athletes/search?last_name=Фёдоров&birth_year=1990", headers=headers
    )
    assert resp.status_code == 200, resp.text
    items = resp.json()
    assert len(items) >= 1
    item = items[0]
    assert item["birth_date"] is None
    assert item["middle_name"] is None
    assert item["city"] is None
    assert item["club"] is None


def test_race_protocol_user_sees_only_employees(client, auth_headers):
    resp = client.get("/api/races/1", headers=auth_headers("user"))
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert {r["result_id"] for r in data["results"]} == {1, 2}
    assert all(r["athlete_id"] is not None for r in data["results"])
    assert all(r["club_raw"] is None for r in data["results"])
    emp_res = next(r for r in data["results"] if r["result_id"] == 1)
    assert emp_res["full_name_raw"] == "Фёдоров Иван"
    assert emp_res["bib"] == "A-7"
    assert data["finishers_count"] == 3
    assert data["sber_finishers_count"] == 2
    assert data["competition"]["total_finishers"] == 3


def test_race_protocol_user_cannot_lift_employees_only(client, auth_headers):
    headers = auth_headers("user")
    page = client.get("/api/races/1?employees_only=false", headers=headers).json()
    assert {r["result_id"] for r in page["results"]} == {1, 2}
    results = client.get("/api/races/1/results?employees_only=false", headers=headers).json()
    assert {r["result_id"] for r in results} == {1, 2}


def test_race_protocol_admin_sees_full_list_with_masked_stranger(client, auth_headers):
    resp = client.get("/api/races/1", headers=auth_headers("admin"))
    assert resp.status_code == 200, resp.text
    results = resp.json()["results"]
    assert len(results) == 3
    stranger = next(r for r in results if r["result_id"] == 3)
    assert stranger["athlete_id"] is None
    assert stranger["full_name_raw"] == "Участник"
    assert stranger["bib"] is None
    assert stranger["club_raw"] is None
    assert stranger["place_abs"] == 3
    assert stranger["chip_time_s"] == 2600


def test_race_protocol_hides_not_employee_and_hidden_from_user(client, auth_headers, imported_url):
    with psycopg.connect(imported_url) as con:
        con.execute("UPDATE athlete SET employee_status='not_employee' WHERE id=2")
        con.commit()
    headers = auth_headers("user")
    page = client.get("/api/races/1?athlete_id=2", headers=headers).json()
    assert {r["result_id"] for r in page["results"]} == {1}
    assert page["pinned_athlete_result"] is None
    assert page["competition"]["athlete_result"] is None
    assert page["sber_finishers_count"] == 1
    assert "rating_leaders" not in page
    found = client.get("/api/races/1/results?search=Иванова", headers=headers).json()
    assert found == []


def _search_ids(client, headers, term):
    return {r["result_id"] for r in client.get(f"/api/races/1/results?search={term}", headers=headers).json()}


def test_protocol_search_never_matches_rows_hidden_from_the_role(client, auth_headers, imported_url):
    user, captain = auth_headers("user"), auth_headers("captain")
    assert _search_ids(client, user, "Фёдоров") == {1}
    assert _search_ids(client, user, "A-7") == {1}
    for headers in (user, captain):
        assert _search_ids(client, headers, "Other") == set()
        assert _search_ids(client, headers, "003") == set()
    assert _search_ids(client, user, "Иванович") == set()

    with psycopg.connect(imported_url) as con:
        con.execute("UPDATE athlete SET is_hidden=true WHERE id=2")
        con.commit()
    for headers in (user, captain):
        assert _search_ids(client, headers, "Иванова") == set()

    with psycopg.connect(imported_url) as con:
        con.execute("UPDATE athlete SET is_hidden=false, employee_status='not_employee' WHERE id=2")
        con.commit()
    for headers in (user, captain):
        assert _search_ids(client, headers, "Иванова") == set()


def _run_anonymization_job(url):
    async def run():
        engine = create_async_engine(url.replace("postgresql:", "postgresql+asyncpg:"))
        try:
            return await anonymize_overdue_not_employees(lambda: AsyncSession(engine))
        finally:
            await engine.dispose()

    return asyncio.run(run())


def test_not_employee_verdict_defers_anonymization_until_grace_passes(
    client, auth_headers, imported_url
):
    headers = auth_headers("admin")
    resp = client.post("/api/admin/verify-queue/2/decision", json={"status": "not_employee"}, headers=headers)
    assert resp.status_code == 200, resp.text
    with psycopg.connect(imported_url) as con:
        row = con.execute("SELECT is_anonymized, full_name_raw FROM result WHERE id=2").fetchone()
        since = con.execute("SELECT not_employee_since FROM athlete WHERE id=2").fetchone()[0]
    assert not row[0] and row[1] != "Участник"
    assert since is not None

    stats = _run_anonymization_job(imported_url)
    assert stats["athletes"] == 0
    with psycopg.connect(imported_url) as con:
        assert not con.execute("SELECT is_anonymized FROM result WHERE id=2").fetchone()[0]

    with psycopg.connect(imported_url) as con:
        con.execute("UPDATE athlete SET not_employee_since = now() - interval '8 days' WHERE id=2")
        con.commit()
    for _ in range(2):
        _run_anonymization_job(imported_url)
    with psycopg.connect(imported_url) as con:
        row = con.execute(
            "SELECT full_name_raw, bib, club_raw, city, birth_date, is_anonymized, position, chip_time_s, birth_year "
            "FROM result WHERE id=2"
        ).fetchone()
        untouched = con.execute("SELECT full_name_raw, is_anonymized FROM result WHERE id=1").fetchone()
        audits = con.execute(
            "SELECT count(*) FROM audit_log WHERE action='anonymize_athlete_results' AND entity_id=2"
        ).fetchone()[0]
    assert row[0] == "Участник"
    assert row[1:5] == (None, None, None, None)
    assert row[5] is True
    assert row[6:] == (2, 2500, 1991)
    assert untouched[0] == "Фёдоров Иван"
    assert not untouched[1]
    assert audits == 1


def test_not_employee_without_since_uses_created_at_fallback(client, imported_url):
    with psycopg.connect(imported_url) as con:
        con.execute(
            "UPDATE athlete SET employee_status='not_employee', not_employee_since=NULL, "
            "created_at = now() - interval '1 day' WHERE id=2"
        )
        con.commit()
    assert _run_anonymization_job(imported_url)["athletes"] == 0
    with psycopg.connect(imported_url) as con:
        assert not con.execute("SELECT is_anonymized FROM result WHERE id=2").fetchone()[0]
        con.execute("UPDATE athlete SET created_at = now() - interval '8 days' WHERE id=2")
        con.commit()
    assert _run_anonymization_job(imported_url)["athletes"] == 1
    with psycopg.connect(imported_url) as con:
        assert con.execute("SELECT is_anonymized FROM result WHERE id=2").fetchone()[0]


def test_revert_within_grace_keeps_data(client, auth_headers, imported_url):
    headers = auth_headers("admin")
    client.post("/api/admin/verify-queue/2/decision", json={"status": "not_employee"}, headers=headers)
    resp = client.post("/api/admin/verify-queue/2/decision", json={"status": "confirmed"}, headers=headers)
    assert resp.status_code == 200, resp.text
    with psycopg.connect(imported_url) as con:
        assert con.execute("SELECT not_employee_since FROM athlete WHERE id=2").fetchone()[0] is None
        con.execute("UPDATE athlete SET not_employee_since = now() - interval '30 days' WHERE id=2")
        con.commit()
    _run_anonymization_job(imported_url)
    with psycopg.connect(imported_url) as con:
        assert not con.execute("SELECT is_anonymized FROM result WHERE id=2").fetchone()[0]


def test_race_protocol_employees_only(client, auth_headers):
    headers = auth_headers("admin")
    resp = client.get("/api/races/1?employees_only=true", headers=headers)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert {r["athlete_id"] for r in data["results"]} == {1, 2}
    assert data["sber_finishers_count"] == 2


def test_rating_api_minimal_fields(client, auth_headers):
    headers = auth_headers("user")
    resp = client.get("/api/rating", headers=headers)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert "rows" in data
    assert len(data["rows"]) >= 1
    row = data["rows"][0]
    allowed_keys = {
        "rank",
        "athlete_id",
        "display_name",
        "birth_year",
        "gender",
        "points",
        "best_points",
        "starts_count",
        "rank_delta",
    }
    assert set(row.keys()).issubset(allowed_keys)


@pytest.mark.asyncio
async def test_anonymize_non_employee_batch(imported_url):
    engine = create_async_engine(
        imported_url.replace("postgresql:", "postgresql+asyncpg:")
    )
    session_factory = async_sessionmaker(engine, class_=AsyncSession)
    async with session_factory() as session:
        updated = await anonymize_non_employee_results(session)
        await session.commit()
        assert updated >= 1

    with psycopg.connect(imported_url) as conn, conn.cursor() as cur:
        cur.execute("SELECT full_name_raw, bib, is_anonymized FROM result WHERE id=3")
        row = cur.fetchone()
        assert row[0] == "Участник"
        assert row[1] is None
        assert row[2] is True

    await engine.dispose()


@pytest.mark.asyncio
async def test_raw_ttl_purging(imported_url, tmp_path):
    f_old = tmp_path / "old.json"
    f_old.write_text('{"old": true}', encoding="utf-8")
    f_new = tmp_path / "new.json"
    f_new.write_text('{"new": true}', encoding="utf-8")

    now = datetime.now(UTC)
    old_time = now - timedelta(days=120)
    new_time = now - timedelta(days=10)

    with psycopg.connect(imported_url) as conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO raw(source_id, request_key, content_hash, storage_path, fetched_at)
            VALUES (1, 'req_old', 'hash_old', %s, %s),
                   (1, 'req_new', 'hash_new', %s, %s)
            """,
            (str(f_old), old_time, str(f_new), new_time),
        )

    engine = create_async_engine(
        imported_url.replace("postgresql:", "postgresql+asyncpg:")
    )
    session_factory = async_sessionmaker(engine, class_=AsyncSession)
    async with session_factory() as session:
        purged = await purge_expired_raw_records(session, days=90)
        await session.commit()
        assert purged == 1

    assert not f_old.exists()
    assert f_new.exists()

    with psycopg.connect(imported_url) as conn, conn.cursor() as cur:
        cur.execute("SELECT purged_at FROM raw WHERE request_key='req_old'")
        assert cur.fetchone()[0] is not None
        cur.execute("SELECT purged_at FROM raw WHERE request_key='req_new'")
        assert cur.fetchone()[0] is None

    await engine.dispose()
