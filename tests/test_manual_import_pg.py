"""Файловый ручной импорт на PostgreSQL: подтверждение, идемпотентность, повторный импорт (нужен TEST_POSTGRES_ADMIN_URL)."""
import psycopg
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.core.database import async_postgres_url
from app.modules.manual_import import service
from app.services.privacy_service import purge_expired_manual_import_drafts

HEADER = "Место;Номер;ФИО;Год рождения;Пол;Клуб;Результат\n"
FULL = HEADER + (
    "1;101;Фёдоров Иван;1990;М;Сбер;0:40:10\n"
    "2;102;Иванова Анна;1991;Ж;Другой;0:41:00\n"
    "3;103;Новый Участник;1985;М;Сбер;0:42:30\n"
)
TWO = HEADER + "1;101;Фёдоров Иван;1990;М;Сбер;0:40:10\n2;103;Новый Участник;1985;М;Сбер;0:42:30\n"


@pytest.fixture
def env(client, imported_url, monkeypatch, auth_headers):
    monkeypatch.setattr(service, "DATABASE_URL", imported_url)
    calls = []
    monkeypatch.setattr(service, "publish_rating", lambda conn, run_id, **kw: calls.append(("publish", kw)))
    monkeypatch.setattr(service, "recalculate_rating_sync", lambda conn, **kw: calls.append(("recalc", kw)))
    with psycopg.connect(imported_url) as conn:
        conn.execute("DELETE FROM result WHERE race_id = 1")
        conn.execute("UPDATE race SET total_count = 0 WHERE id = 1")
        conn.execute("UPDATE competition SET date_begin = current_date WHERE id = 1")
        conn.execute("""INSERT INTO race(id, competition_id, external_id, name, race_type, place_by, is_final_protocol, total_count)
                        VALUES (2, 1, 'r2', 'Другая', 'individual', 'chip', true, 1)""")
        conn.execute("""INSERT INTO result(race_id, external_participant_id, full_name_raw, gender, status, position, chip_time_s)
                        VALUES (2, 'src-1', 'Чужой Участник', 'M', 'FIN', 1, 100)""")
    return {"client": client, "url": imported_url, "headers": auth_headers("admin"), "calls": calls}


def preview(env, text=FULL, race_id=1, headers=None):
    return env["client"].post(
        f"/api/admin/races/{race_id}/manual-import/preview",
        files={"file": ("p.csv", text.encode(), "text/csv")}, headers=headers or env["headers"],
    )


def confirm(env, token, race_id=1):
    return env["client"].post(
        f"/api/admin/races/{race_id}/manual-import/confirm", json={"draft_token": token}, headers=env["headers"],
    )


def db(env, sql, params=()):
    with psycopg.connect(env["url"]) as conn:
        return conn.execute(sql, params or None).fetchall()


def test_preview_does_not_change_site_data(env):
    body = preview(env).json()
    assert body["can_confirm"] and body["linking"]["linked"] == 2 and body["linking"]["new_athletes"] == 1
    assert db(env, "SELECT count(*) FROM result WHERE race_id = 1") == [(0,)]
    assert env["calls"] == []


def test_confirm_writes_rows_links_athletes_and_recalculates_once(env):
    token = preview(env).json()["draft_token"]
    response = confirm(env, token)
    assert response.status_code == 200, response.text
    assert response.json()["imported_rows"] == 3 and response.json()["replayed"] is False
    assert db(env, "SELECT total_count FROM race WHERE id = 1") == [(3,)]
    assert db(env, "SELECT count(*) FROM result WHERE race_id = 1 AND external_participant_id LIKE 'manual:%'") == [(3,)]
    assert db(env, """SELECT l.athlete_id FROM result r JOIN result_athlete l ON l.result_id = r.id
                      WHERE r.race_id = 1 AND r.bib = '101'""") == [(1,)]
    assert len(env["calls"]) == 1
    assert db(env, "SELECT count(*) FROM audit_log WHERE action = 'manual_import_confirm'") == [(1,)]
    assert db(env, "SELECT status, payload IS NULL FROM manual_import_draft") == [("confirmed", True)]


def test_confirm_twice_is_idempotent(env):
    token = preview(env).json()["draft_token"]
    first = confirm(env, token).json()
    second = confirm(env, token).json()
    assert second["replayed"] is True
    assert {k: v for k, v in first.items() if k != "replayed"} == {k: v for k, v in second.items() if k != "replayed"}
    assert db(env, "SELECT count(*) FROM result WHERE race_id = 1") == [(3,)]
    assert len(env["calls"]) == 1
    assert db(env, "SELECT count(*) FROM audit_log WHERE action = 'manual_import_confirm'") == [(1,)]


def test_reimport_replaces_manual_rows_keeps_ids_and_total_count(env):
    confirm(env, preview(env).json()["draft_token"])
    ids_before = dict(db(env, "SELECT bib, id FROM result WHERE race_id = 1"))
    again = confirm(env, preview(env).json()["draft_token"]).json()
    assert again["replayed"] is False and again["removed_rows"] == 0
    assert dict(db(env, "SELECT bib, id FROM result WHERE race_id = 1")) == ids_before
    shrunk = confirm(env, preview(env, TWO).json()["draft_token"]).json()
    assert shrunk["removed_rows"] == 1 and shrunk["total_count"] == 2
    assert db(env, "SELECT count(*) FROM result WHERE race_id = 1") == [(2,)]
    assert db(env, "SELECT total_count FROM race WHERE id = 1") == [(2,)]


def test_other_races_and_sources_are_untouched(env):
    confirm(env, preview(env).json()["draft_token"])
    assert db(env, "SELECT external_participant_id, full_name_raw FROM result WHERE race_id = 2") == [
        ("src-1", "Чужой Участник"),
    ]


def test_foreign_rows_in_same_race_block_confirm(env):
    with psycopg.connect(env["url"]) as conn:
        conn.execute("""INSERT INTO result(race_id, external_participant_id, full_name_raw, gender, status, position, chip_time_s)
                        VALUES (1, 'src-9', 'Чужой', 'M', 'FIN', 9, 100)""")
    body = preview(env).json()
    assert body["can_confirm"] is False and body["existing"]["foreign_rows"] == 1
    assert db(env, "SELECT count(*) FROM manual_import_draft") == [(0,)]


def test_validate_failure_writes_nothing(env):
    bad = HEADER + "1;101;Фёдоров Иван;1990;М;Сбер;0:50:00\n2;102;Иванова Анна;1991;Ж;;0:41:00\n"
    body = preview(env, bad).json()
    assert body["validation_ok"] is False and body["can_confirm"] is False and body["draft_token"] is None
    assert db(env, "SELECT count(*) FROM result WHERE race_id = 1") == [(0,)]


def test_confirm_rejected_when_data_changed_after_preview(env):
    token = preview(env).json()["draft_token"]
    with psycopg.connect(env["url"]) as conn:
        conn.execute("""INSERT INTO result(race_id, external_participant_id, full_name_raw, gender, status, position, chip_time_s)
                        VALUES (1, 'src-9', 'Чужой', 'M', 'FIN', 9, 100)""")
    assert confirm(env, token).status_code == 409
    assert db(env, "SELECT status FROM manual_import_draft") == [("draft",)]


def test_expired_draft_gone_and_wrong_race_404(env):
    token = preview(env).json()["draft_token"]
    assert confirm(env, token, race_id=2).status_code == 404
    with psycopg.connect(env["url"]) as conn:
        conn.execute("UPDATE manual_import_draft SET expires_at = now() - interval '1 minute'")
    assert confirm(env, token).status_code == 410


def test_user_forbidden_with_real_auth(env, auth_headers):
    assert preview(env, headers=auth_headers("user")).status_code == 403


@pytest.mark.asyncio
async def test_expired_drafts_are_purged(env):
    token = preview(env).json()["draft_token"]
    with psycopg.connect(env["url"]) as conn:
        conn.execute("UPDATE manual_import_draft SET expires_at = now() - interval '1 minute'")
    engine = create_async_engine(async_postgres_url(env["url"]))
    try:
        async with AsyncSession(engine) as session, session.begin():
            assert await purge_expired_manual_import_drafts(session) == 1
    finally:
        await engine.dispose()
    assert token and db(env, "SELECT count(*) FROM manual_import_draft") == [(0,)]
