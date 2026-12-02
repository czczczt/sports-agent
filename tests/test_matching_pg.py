"""Миграция привязок, pg_trgm-кандидаты, пометки и повторная привязка на PostgreSQL (без TEST_POSTGRES_ADMIN_URL пропускается)."""

import asyncio
import copy

import psycopg
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.core.database import async_postgres_url
from app.modules.matching.moderation import Actor, LinkModerationRepository, apply_decision
from app.modules.matching.schemas import LinkDecision
from app.modules.matching.service import relink_unlinked
from app.modules.privacy.service import anonymize_athlete_results
from app.pipeline.collection_repository import save_event
from tests.conftest import alembic


def event(rows, code="ev1"):
    base = {"sport": "run", "place_by": "chip", "is_final": True, "total_count": len(rows)}
    return {
        "competition": {"external_id": code, "title": "Забег", "sport": "run", "date_begin": "2026-10-03",
                        "url": f"https://example.test/{code}"},
        "races": [{"race": {**base, "external_id": "r1", "name_raw": "10 км", "distance_km": 10.0,
                            "race_type": "individual"}, "rows": rows}],
    }


def row(pid, name, year=None, age=None, gender="M", club=None, **extra):
    return {"external_participant_id": pid, "full_name_raw": name, "gender": gender, "birth_year": year, "age": age,
            "club_raw": club, "status": "FIN", "place_abs": int(pid), "chip_time_s": 1500.0 + int(pid), **extra}


def athlete(con, name, key, year, status="presumed", gender="M"):
    return con.execute(
        "INSERT INTO athlete(display_name, name_key, gender, birth_year, employee_status) "
        "VALUES (%s, %s, %s, %s, %s) RETURNING id", (name, key, gender, year, status),
    ).fetchone()[0]


@pytest.fixture
def con(migrated_url):
    with psycopg.connect(migrated_url) as connection:
        connection.execute("INSERT INTO source(id, name, base_url, platform) VALUES (1, 's', 'https://example.test', 't')")
        yield connection


def links(con):
    return con.execute(
        "SELECT r.external_participant_id, l.athlete_id, l.status FROM result_athlete l "
        "JOIN result r ON r.id = l.result_id ORDER BY 1"
    ).fetchall()


def test_migration_roundtrip_keeps_existing_links_auto(postgres_url):
    alembic(postgres_url, "20261201_26")
    with psycopg.connect(postgres_url) as connection:
        connection.execute("INSERT INTO source(id, name, base_url, platform) VALUES (1, 's', 'https://example.test', 't')")
        connection.execute("INSERT INTO competition(id, source_id, external_id, code, name, date_begin, date_end) "
                           "VALUES (1, 1, 'e', 'e', 'E', '2026-01-01', '2026-01-01')")
        connection.execute("INSERT INTO race(id, competition_id, external_id, name, race_type) VALUES (1, 1, 'r', 'R', 'individual')")
        connection.execute("INSERT INTO result(id, race_id, external_participant_id, full_name_raw) VALUES (1, 1, 'p', 'А Б')")
        connection.execute("INSERT INTO athlete(id, display_name, name_key, employee_status) VALUES (1, 'А Б', 'а б', 'presumed')")
        connection.execute("INSERT INTO result_athlete(result_id, athlete_id) VALUES (1, 1)")
        connection.commit()
    alembic(postgres_url)
    with psycopg.connect(postgres_url) as connection:
        assert connection.execute("SELECT status, score FROM result_athlete").fetchone() == ("auto", None)
        assert connection.execute("SELECT to_regclass('athlete_alias'), to_regclass('link_proposal')").fetchone() == (
            "athlete_alias", "link_proposal")
    alembic(postgres_url, "20261201_26", "downgrade")
    with psycopg.connect(postgres_url) as connection:
        assert connection.execute("SELECT to_regclass('link_proposal')").fetchone()[0] is None
        assert connection.execute(
            "SELECT count(*) FROM information_schema.columns WHERE table_name='result_athlete' AND column_name='status'"
        ).fetchone()[0] == 0
    alembic(postgres_url)


def test_status_check_rejects_unknown_values(con):
    save_event(con, 1, event([row("1", "Сидоров Пётр", 1980, club="Сбер")]))
    with pytest.raises(psycopg.errors.CheckViolation):
        con.execute("UPDATE result_athlete SET status='pending'")


def test_exact_candidate_is_linked_and_unknown_person_without_sber_is_not(con):
    athlete_id = athlete(con, "Иванов Иван", "иван иванов", 1985)
    save_event(con, 1, event([row("1", "Иванов Иван", 1985), row("2", "Петров Пётр", 1980)]))
    assert links(con) == [("1", athlete_id, "auto")]
    assert con.execute("SELECT count(*) FROM athlete").fetchone()[0] == 1


def test_swapped_latin_and_age_derived_rows_match_by_trigrams(con):
    athlete_id = athlete(con, "Иванов Иван", "иван иванов", 1985)
    save_event(con, 1, event([
        row("1", "Ivan Ivanov", 1985), row("2", "Иван Иванов", None, age=41), row("3", "Иванов Ивн", 1985),
    ]))
    assert [item[:2] for item in links(con)] == [("1", athlete_id), ("2", athlete_id), ("3", athlete_id)]


def test_uncertain_row_creates_proposal_not_link_and_hides_from_rating_join(con):
    athlete_id = athlete(con, "Иванов Иван", "иван иванов", 1985)
    save_event(con, 1, event([row("1", "Иванов Иван", 1986)]))
    assert links(con) == []
    status, sport, candidates = con.execute("SELECT status, sport, candidates FROM link_proposal").fetchone()
    assert (status, sport, candidates[0]["athlete_id"]) == ("pending", "run", athlete_id)
    assert con.execute("SELECT count(*) FROM web_result WHERE athlete_id IS NOT NULL").fetchone()[0] == 0


def test_hard_rejects_gender_and_year_gap(con):
    athlete(con, "Иванова Анна", "анна иванова", 1985, gender="F")
    save_event(con, 1, event([row("1", "Иванова Анна", 1985, gender="M"), row("2", "Иванова Анна", 1990, gender="F")]))
    assert links(con) == [] and con.execute("SELECT count(*) FROM link_proposal").fetchone()[0] == 0


def test_namesakes_without_birth_data_go_to_moderation(con):
    athlete(con, "Иванов Иван", "иван иванов", 1985)
    athlete(con, "Иванов Иван", "иван иванов", 1990)
    save_event(con, 1, event([row("1", "Иванов Иван")]))
    assert links(con) == []
    assert len(con.execute("SELECT candidates FROM link_proposal").fetchone()[0]) == 2


def test_sber_row_without_candidates_creates_presumed_athlete_once(con):
    save_event(con, 1, event([row("1", "Сидоров Пётр", 1980, club="СберРядом")]))
    save_event(con, 1, copy.deepcopy(event([row("1", "Сидоров Пётр", 1980, club="СберРядом")])))
    assert con.execute("SELECT count(*), min(employee_status) FROM athlete").fetchone() == (1, "presumed")
    assert len(links(con)) == 1


def test_alias_is_used_for_candidate_search(con):
    athlete_id = athlete(con, "Иванов Иван", "иван иванов", 1985)
    con.execute("INSERT INTO athlete_alias(athlete_id, name_key, full_name) VALUES (%s, 'ваня иванов', 'Иванов Ваня')",
                (athlete_id,))
    save_event(con, 1, event([row("1", "Иванов Ваня", 1985)]))
    assert links(con) == [("1", athlete_id, "auto")]


def test_new_athlete_triggers_retroactive_relink_within_collection_batch(con):
    save_event(con, 1, event([row("1", "Орлов Олег", 1990)], code="old"))
    assert links(con) == []
    athlete_id = athlete(con, "Орлов Олег", "олег орлов", 1990)
    stats = relink_unlinked(con, [athlete_id])
    assert stats.linked == 1 and stats.sports == {"run"}
    assert links(con) == [("1", athlete_id, "auto")]


def test_relink_resolves_pending_proposal_and_counts_relay_members(con):
    athlete_id = athlete(con, "Иванов Иван", "иван иванов", 1985)
    save_event(con, 1, event([row("1", "Иванов Иван", 1986)]))
    con.execute("UPDATE athlete SET birth_year = 1986 WHERE id=%s", (athlete_id,))
    relink_unlinked(con, [athlete_id])
    assert con.execute("SELECT status, decision FROM link_proposal").fetchone() == ("resolved", "auto")
    assert [item[:2] for item in links(con)] == [("1", athlete_id)]


def test_relink_skips_anonymized_rows_and_rejected_proposal_with_same_candidates(con):
    athlete_id = athlete(con, "Иванов Иван", "иван иванов", 1985)
    save_event(con, 1, event([row("1", "Иванов Иван", 1986), row("2", "Иванов Иван", 1985)]))
    con.execute("UPDATE link_proposal SET status='rejected'")
    con.execute("DELETE FROM result_athlete")
    con.execute("UPDATE result SET is_anonymized=true WHERE external_participant_id='2'")
    stats = relink_unlinked(con, [athlete_id])
    assert stats.linked == 0
    assert con.execute("SELECT status FROM link_proposal").fetchone()[0] == "rejected"


def test_relink_links_relay_members_by_name(con):
    athlete_id = athlete(con, "Иванов Иван", "иван иванов", 1985)
    team = {"external_participant_id": "t", "full_name_raw": "Команда", "gender": None, "status": "FIN",
            "place_abs": 1, "chip_time_s": 100.0, "members": [
                {"external_participant_id": "m1", "full_name_raw": "Иванов Иван", "gender": "M", "birth_year": 1985,
                 "club_raw": None, "legs": 1, "splits": None}]}
    payload = event([team])
    payload["races"][0]["race"].update(
        race_type="relay", sport="triathlon", name_raw="IRONSTAR 1/8 ЭСТАФЕТА", distance_km=25.5)
    payload["competition"]["sport"] = "triathlon"
    save_event(con, 1, payload)
    assert con.execute("SELECT athlete_id FROM relay_member").fetchone()[0] == athlete_id


def test_anonymization_drops_pending_proposals_of_the_athlete_rows(migrated_url, con):
    athlete_id = athlete(con, "Иванов Иван", "иван иванов", 1985)
    save_event(con, 1, event([row("1", "Иванов Иван", 1985), row("2", "Иванов Иван", 1986)]))
    assert con.execute("SELECT count(*) FROM link_proposal").fetchone()[0] == 1
    con.execute("UPDATE result SET is_anonymized=true WHERE external_participant_id='2'")
    con.commit()

    async def run(url):
        engine = create_async_engine(async_postgres_url(url))
        async with AsyncSession(engine) as session, session.begin():
            await anonymize_athlete_results(session, athlete_id, None)
        await engine.dispose()

    asyncio.run(run(migrated_url))
    assert con.execute("SELECT count(*) FROM link_proposal").fetchone()[0] == 0


def test_moderation_confirm_adds_alias_and_confirmed_link(migrated_url, con):
    athlete_id = athlete(con, "Иванов Иван", "иван иванов", 1985)
    save_event(con, 1, event([row("1", "Иванов Ваня", 1986)]))
    con.commit()
    proposal_id = con.execute("SELECT id FROM link_proposal").fetchone()[0]
    user_id = con.execute("INSERT INTO app_user(username, email, password_hash, role, status) "
                          "VALUES ('adm','a@x.test','x','admin','active') RETURNING id").fetchone()[0]
    con.commit()

    async def run():
        engine = create_async_engine(async_postgres_url(migrated_url))
        async with AsyncSession(engine) as session, session.begin():
            repo = LinkModerationRepository(session)
            actor = Actor(user_id, "admin", ())
            assert await repo.count(actor) == 1
            return await apply_decision(repo, actor, proposal_id, LinkDecision(action="confirm"))

    result, linked = asyncio.run(run())
    assert linked == athlete_id and result.status == "resolved"
    assert con.execute("SELECT status, decided_by FROM result_athlete").fetchone() == ("confirmed", user_id)
    assert con.execute("SELECT name_key FROM athlete_alias").fetchone()[0] == "ваня иванов"
    assert con.execute("SELECT action FROM audit_log WHERE entity='result'").fetchone()[0] == "link_confirm"


def test_trigram_indexes_exist_for_name_lookups(con):
    names = {row[0] for row in con.execute(
        "SELECT indexname FROM pg_indexes WHERE indexname IN "
        "('athlete_name_key_trgm','athlete_alias_name_key_trgm','result_full_name_trgm','relay_member_full_name_trgm')"
    ).fetchall()}
    assert len(names) == 4


def test_moderator_rejected_athlete_is_not_auto_linked_by_later_relink(con):
    athlete_id = athlete(con, "Иванов Иван", "иван иванов", 1985)
    save_event(con, 1, event([row("1", "Иванов Иван", 1986)]))
    con.execute("UPDATE link_proposal SET status='rejected'")
    con.execute("UPDATE athlete SET birth_year = 1986 WHERE id=%s", (athlete_id,))
    stats = relink_unlinked(con, [athlete_id])
    assert stats.linked == 0 and links(con) == []


def test_age_derived_row_rejects_candidate_outside_interval(con):
    athlete(con, "Иванов Иван", "иван иванов", 1983)
    save_event(con, 1, event([row("1", "Иванов Иван", None, age=41)]))
    assert links(con) == [] and con.execute("SELECT count(*) FROM link_proposal").fetchone()[0] == 0


def ironstar_event(source_code, club):
    base = {"sport": "triathlon", "place_by": "chip", "is_final": True, "total_count": 2}
    rows = [{"external_participant_id": f"{source_code}-{n}", "full_name_raw": name, "gender": "M", "birth_year": None,
             "club_raw": club if n == 1 else None, "status": "FIN", "place_abs": n, "chip_time_s": 14000.0 + n * 60}
            for n, name in ((1, "Первов Иван"), (2, "Второв Пётр"))]
    return {
        "competition": {"external_id": source_code, "title": "IRONSTAR СИРИУС 2026", "sport": "triathlon",
                        "date_begin": "2026-10-02", "url": f"https://example.test/{source_code}"},
        "races": [{"race": {**base, "external_id": "r1", "name_raw": "IRONSTAR 113 СИРИУС 2026",
                            "distance_km": 113.0 if source_code == "ironstarsite" else 0, "race_type": "individual"},
                   "rows": rows}],
    }


def test_rr_ironstar_rows_are_mirrors_of_iron_star_site_rows_in_either_order(con):
    con.execute("INSERT INTO source(id, name, base_url, platform) VALUES (2, 'ironstarsite', 'https://example.test', 't')")
    con.execute("UPDATE source SET name = 'ironstar' WHERE id = 1")
    for order in ((1, 2), (2, 1)):
        con.execute("DELETE FROM result_athlete")
        con.execute("DELETE FROM result")
        con.execute("DELETE FROM race")
        con.execute("DELETE FROM competition")
        for source_id in order:
            code = "ironstar" if source_id == 1 else "ironstarsite"
            save_event(con, source_id, ironstar_event(code, "Sberbank Triathlon Team"))
        mirrors = con.execute(
            """SELECT mirror.external_participant_id, official.external_participant_id, official.club_raw
               FROM result mirror JOIN result official ON official.id = mirror.duplicate_of ORDER BY 1"""
        ).fetchall()
        assert mirrors == [("ironstar-1", "ironstarsite-1", "Sberbank Triathlon Team"),
                           ("ironstar-2", "ironstarsite-2", None)]
        assert con.execute("SELECT count(*) FROM result WHERE duplicate_of IS NULL").fetchone()[0] == 2
