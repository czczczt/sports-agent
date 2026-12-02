"""Сплиты, состав эстафет, класс дистанции триатлона и обезличивание состава (PostgreSQL; без TEST_POSTGRES_ADMIN_URL пропускается)."""

import asyncio
import copy

import psycopg
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.core.names import norm_name
from app.modules.events.web_repository import EventsWebRepository
from app.modules.privacy.service import anonymize_athlete_results, anonymize_non_employee_results
from app.pipeline.collection_repository import save_event
from tests.conftest import alembic

SPLITS = [{"code": "swim", "time_s": 1450.0}, {"code": "t1", "time_s": 189.0}, {"code": "bike", "time_s": 7687.0}]


def member(pid, name, legs=1, year=1990, gender="M"):
    return {"external_participant_id": pid, "full_name_raw": name, "gender": gender, "birth_year": year,
            "club_raw": None, "legs": legs, "splits": SPLITS[:2]}


def make_event():
    team = {"external_participant_id": "team-1", "full_name_raw": "Команда", "gender": None, "status": "FIN",
            "place_abs": 1, "chip_time_s": 14000.0, "age_group": "Relay.Mix", "splits": None,
            "members": [member("m1", "Пример Анна", gender="F", year=1991), member("m2", "Образцов Пётр"),
                        member("m3", "Макетов Олег", year=1985)]}
    person = {"external_participant_id": "p1", "full_name_raw": "Тестов Иван", "gender": "M", "birth_year": 1988,
              "club_raw": "Сбер", "status": "FIN", "place_abs": 1, "chip_time_s": 13000.0, "splits": SPLITS}
    base = {"sport": "triathlon", "place_by": "chip", "is_final": True, "total_count": 1}
    return {
        "competition": {"external_id": "ev1", "title": "IRONSTAR Тест", "sport": "triathlon",
                        "date_begin": "2026-10-03", "url": "https://example.test/ev1"},
        "races": [
            {"race": {**base, "external_id": "ind", "name_raw": "IRONSTAR 113 ТЕСТ", "race_type": "individual"},
             "rows": [person]},
            {"race": {**base, "external_id": "rel", "name_raw": "IRONSTAR 1/8 ЭСТАФЕТА", "distance_km": 25.5,
                      "race_type": "relay"}, "rows": [team]},
        ],
    }


@pytest.fixture
def con(migrated_url):
    with psycopg.connect(migrated_url) as connection:
        connection.execute("INSERT INTO source(id, name, base_url, platform) VALUES (1, 's', 'https://example.test', 't')")
        yield connection


def test_class_splits_and_members_are_saved_and_resave_is_idempotent(con):
    save_event(con, 1, make_event())
    save_event(con, 1, copy.deepcopy(make_event()))
    classes = dict(con.execute("SELECT external_id, source_distance_class FROM race").fetchall())
    assert classes == {"ind": "half", "rel": "sprint"}
    assert con.execute("SELECT splits FROM result WHERE external_participant_id='p1'").fetchone()[0] == SPLITS
    assert con.execute("SELECT splits FROM result WHERE external_participant_id='team-1'").fetchone()[0] is None
    members = con.execute(
        "SELECT external_participant_id, legs, full_name_raw, splits FROM relay_member ORDER BY external_participant_id"
    ).fetchall()
    assert [m[:3] for m in members] == [("m1", 1, "Пример Анна"), ("m2", 1, "Образцов Пётр"), ("m3", 1, "Макетов Олег")]
    assert members[0][3] == SPLITS[:2]
    assert con.execute("SELECT count(*) FROM result").fetchone()[0] == 2


def test_manual_scoring_class_keeps_priority_over_detected_class(con):
    save_event(con, 1, make_event())
    con.execute("UPDATE race SET scoring_class='olympic' WHERE external_id='ind'")
    save_event(con, 1, make_event())
    assert con.execute(
        "SELECT scoring_class, source_distance_class FROM race WHERE external_id='ind'"
    ).fetchone() == ("olympic", "half")


def test_member_is_linked_to_existing_athlete_by_name_gender_and_birth_year(con):
    athlete_id = con.execute(
        "INSERT INTO athlete(display_name, name_key, gender, birth_year, employee_status) "
        "VALUES ('Образцов Пётр', %s, 'M', 1990, 'confirmed') RETURNING id", (norm_name("Образцов Пётр"),)
    ).fetchone()[0]
    save_event(con, 1, make_event())
    linked = con.execute("SELECT external_participant_id, athlete_id, link_status FROM relay_member "
                         "WHERE athlete_id IS NOT NULL").fetchall()
    assert linked == [("m2", athlete_id, "auto")]


def test_dropped_member_is_removed_on_resave(con):
    save_event(con, 1, make_event())
    event = make_event()
    event["races"][1]["rows"][0]["members"].pop()
    save_event(con, 1, event)
    assert con.execute("SELECT count(*) FROM relay_member").fetchone()[0] == 2


def run(url, job):
    async def go():
        engine = create_async_engine(url.replace("postgresql:", "postgresql+asyncpg:"))
        try:
            async with AsyncSession(engine) as session:
                async with session.begin():
                    return await job(session)
        finally:
            await engine.dispose()

    return asyncio.run(go())


def test_non_employee_anonymization_scrubs_members_but_keeps_times_and_resave_keeps_it(migrated_url, con):
    save_event(con, 1, make_event())
    con.commit()
    run(migrated_url, anonymize_non_employee_results)
    rows = con.execute("SELECT full_name_raw, club_raw, is_anonymized, legs, splits FROM relay_member").fetchall()
    assert all(r[:3] == ("Участник", None, True) and r[3] == 1 and r[4] == SPLITS[:2] for r in rows)
    save_event(con, 1, make_event())
    again = con.execute("SELECT full_name_raw, is_anonymized FROM relay_member").fetchall()
    assert set(again) == {("Участник", True)}


def test_athlete_verdict_scrubs_only_linked_member(migrated_url, con):
    athlete_id = con.execute(
        "INSERT INTO athlete(display_name, name_key, gender, birth_year, employee_status, excluded_at) "
        "VALUES ('Образцов Пётр', 'x', 'M', 1990, 'former', now()) RETURNING id"
    ).fetchone()[0]
    save_event(con, 1, make_event())
    con.execute("UPDATE relay_member SET athlete_id=%s WHERE external_participant_id='m2'", (athlete_id,))
    con.commit()
    run(migrated_url, lambda session: anonymize_athlete_results(session, athlete_id, None))
    state = dict(con.execute("SELECT external_participant_id, full_name_raw FROM relay_member").fetchall())
    assert state["m2"] == "Участник" and state["m1"] == "Пример Анна"


def test_protocol_members_are_masked_unless_visible_employee(migrated_url, con):
    visible = con.execute(
        "INSERT INTO athlete(display_name, name_key, gender, birth_year, employee_status) "
        "VALUES ('Образцов Пётр', 'o', 'M', 1990, 'confirmed') RETURNING id"
    ).fetchone()[0]
    save_event(con, 1, make_event())
    race_id = con.execute("SELECT id FROM race WHERE external_id='rel'").fetchone()[0]
    con.execute("UPDATE relay_member SET athlete_id=%s WHERE external_participant_id='m2'", (visible,))
    con.commit()

    async def members(session):
        repo = EventsWebRepository(session)
        return await repo.relay_members(race_id)

    rows = run(migrated_url, members)
    by_name = {r["full_name_raw"]: r for r in rows}
    assert by_name["Образцов Пётр"]["athlete_id"] == visible and by_name["Образцов Пётр"]["birth_year"] == 1990
    hidden = [r for r in rows if r["full_name_raw"] == "Участник"]
    assert len(hidden) == 2 and all(r["athlete_id"] is None and r["birth_year"] is None for r in hidden)
    assert all(r["splits"] == SPLITS[:2] and r["legs"] == 1 for r in rows)


def test_migration_downgrade_and_upgrade_roundtrip(postgres_url):
    alembic(postgres_url)
    alembic(postgres_url, "20261201_22", action="downgrade")
    with psycopg.connect(postgres_url) as connection:
        assert connection.execute("SELECT to_regclass('relay_member')").fetchone()[0] is None
        assert connection.execute(
            "SELECT count(*) FROM information_schema.columns WHERE table_name IN ('result','web_result') AND column_name='splits'"
        ).fetchone()[0] == 0
    alembic(postgres_url)
    with psycopg.connect(postgres_url) as connection:
        assert connection.execute("SELECT to_regclass('relay_member')").fetchone()[0] is not None
        assert connection.execute("SELECT count(*) FROM web_result WHERE false").fetchone()[0] == 0


def _team_race_id(con):
    return con.execute("SELECT id FROM race WHERE external_id='rel'").fetchone()[0]


def _employee(con, status):
    return con.execute(
        "INSERT INTO athlete(display_name, name_key, gender, birth_year, employee_status) "
        "VALUES ('Образцов Пётр', 'o', 'M', 1990, %s) RETURNING id", (status,)
    ).fetchone()[0]


def _protocol(url, race_id, **kwargs):
    async def rows(session):
        return await EventsWebRepository(session).protocol(race_id, **kwargs)

    return run(url, rows)


def test_team_row_is_visible_to_users_only_through_a_visible_employee_member(migrated_url, con):
    save_event(con, 1, make_event())
    race_id = _team_race_id(con)
    con.commit()
    assert _protocol(migrated_url, race_id, employees_only=True) == []

    con.execute("UPDATE relay_member SET athlete_id=%s WHERE external_participant_id='m2'", (_employee(con, "confirmed"),))
    con.commit()
    (team,) = _protocol(migrated_url, race_id, employees_only=True)
    assert team["visible"] is True and team["full_name_raw"] == "Команда"

    con.execute("UPDATE athlete SET excluded_at=now()")
    con.commit()
    assert _protocol(migrated_url, race_id, employees_only=True) == []
    (hidden,) = _protocol(migrated_url, race_id, employees_only=False, privileged=True)
    assert hidden["visible"] is False and hidden["full_name_raw"] == "Участник"


def test_search_by_member_name_finds_team_only_for_visible_employee(migrated_url, con):
    save_event(con, 1, make_event())
    race_id = _team_race_id(con)
    athlete_id = _employee(con, "presumed")
    con.execute("UPDATE athlete SET name_key=%s WHERE id=%s", (norm_name("Образцов Пётр"), athlete_id))
    con.execute("UPDATE relay_member SET athlete_id=%s WHERE external_participant_id='m2'", (athlete_id,))
    con.commit()
    assert len(_protocol(migrated_url, race_id, search="Образцов", employees_only=True)) == 1
    assert _protocol(migrated_url, race_id, search="Макетов", employees_only=True) == []


def test_non_employee_job_keeps_team_row_with_employee_member(migrated_url, con):
    save_event(con, 1, make_event())
    con.execute("UPDATE relay_member SET athlete_id=%s WHERE external_participant_id='m2'", (_employee(con, "confirmed"),))
    con.commit()
    run(migrated_url, anonymize_non_employee_results)
    assert con.execute(
        "SELECT is_anonymized FROM result WHERE external_participant_id='team-1'"
    ).fetchone()[0] is not True


def test_resave_without_splits_keeps_stored_splits(con):
    save_event(con, 1, make_event())
    event = make_event()
    event["races"][0]["rows"][0]["splits"] = None
    save_event(con, 1, event)
    assert con.execute("SELECT splits FROM result WHERE external_participant_id='p1'").fetchone()[0] == SPLITS


def test_member_team_is_found_for_pinning_and_counted_as_sber_finisher(migrated_url, con):
    save_event(con, 1, make_event())
    race_id = _team_race_id(con)
    athlete_id = _employee(con, "confirmed")
    con.execute("UPDATE relay_member SET athlete_id=%s WHERE external_participant_id='m2'", (athlete_id,))
    con.commit()

    async def probe(session):
        repo = EventsWebRepository(session)
        return await repo.athlete_result(race_id, athlete_id), await repo.race_counts(race_id)

    pinned, counts = run(migrated_url, probe)
    assert pinned["full_name_raw"] == "Команда" and pinned["visible"] is True
    assert counts["sber_finishers"] == 1


def test_resave_keeps_birth_year_and_gender_of_anonymized_member(migrated_url, con):
    save_event(con, 1, make_event())
    con.commit()
    run(migrated_url, anonymize_non_employee_results)
    event = make_event()
    for item in event["races"][1]["rows"][0]["members"]:
        item["birth_year"], item["gender"] = 1970, "M"
    save_event(con, 1, event)
    state = con.execute("SELECT birth_year, gender FROM relay_member WHERE external_participant_id='m1'").fetchone()
    assert state == (1991, "F")
