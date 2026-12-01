"""Паттерны клуба на PostgreSQL: сид миграции, SQL отчёта, перезапуск детектора (нужен TEST_POSTGRES_ADMIN_URL)."""
import psycopg
import pytest

from app.modules.matching import club_rerun, clubs
from parser_running.normalize import DEFAULT_CLUB_PATTERNS


@pytest.fixture
def con(imported_url):
    clubs.invalidate()
    with psycopg.connect(imported_url) as connection:
        connection.execute("DELETE FROM result_athlete")
        yield connection
    clubs.invalidate()


def add_result(con, name, club, birth_year=1990, gender="M", anonymized=False):
    return con.execute(
        """INSERT INTO result(race_id, full_name_raw, gender, birth_year, club_raw, status, is_anonymized)
           VALUES (1, %s, %s, %s, %s, 'FIN', %s) RETURNING id""",
        (name, gender, birth_year, club, anonymized),
    ).fetchone()[0]


def test_migration_seeds_default_patterns(con):
    rows = con.execute("SELECT kind, match, pattern FROM club_pattern").fetchall()
    assert sorted(rows) == sorted(DEFAULT_CLUB_PATTERNS)


def test_patterns_are_unique_and_validated(con):
    with pytest.raises(psycopg.errors.UniqueViolation):
        con.execute("INSERT INTO club_pattern(kind, match, pattern) VALUES ('include', 'substring', 'сбер')")


def test_report_sql_counts_rows_and_linked_athletes_and_skips_anonymized(con):
    con.execute("DELETE FROM result WHERE id > 3")
    first = add_result(con, "Сидоров Пётр", "Сбербанк")
    second = add_result(con, "Сидоров Пётр", "Сбербанк")
    add_result(con, "Скрытый Участник", "Сбербанк", anonymized=True)
    athlete = con.execute(
        "INSERT INTO athlete(display_name, name_key, gender, birth_year) VALUES ('Сидоров Пётр','пётр сидоров','M',1990) RETURNING id"
    ).fetchone()[0]
    con.execute("INSERT INTO result_athlete VALUES (%s,%s),(%s,%s)", (first, athlete, second, athlete))
    stats = {r[0]: (r[1], r[2]) for r in con.execute(clubs.CLUB_STATS_SQL).fetchall()}
    assert stats["Сбербанк"] == (2, 1)


def test_rerun_after_pattern_change_links_rows_and_flags_orphans(con):
    con.execute("DELETE FROM result WHERE id > 3")
    new_club = add_result(con, "Новиков Олег", "Сбер-Север", birth_year=1985)
    stale = con.execute(
        """INSERT INTO athlete(display_name, name_key, gender, birth_year, club, employee_status)
           VALUES ('Старый Иван','иван старый','M',1970,'Айсберг-Ран','presumed') RETURNING id"""
    ).fetchone()[0]
    stale_result = add_result(con, "Старый Иван", "Айсберг-Ран", birth_year=1970)
    con.execute("INSERT INTO result_athlete VALUES (%s,%s)", (stale_result, stale))
    con.execute("INSERT INTO club(name_raw, is_sber) VALUES ('Айсберг-Ран', true), ('Сбер-Север', false)")

    summary = club_rerun.rerun_detector(con, None)

    assert summary["rows_linked"] == 1 and summary["athletes_flagged"] == 1
    linked = con.execute(
        "SELECT a.employee_status FROM result_athlete l JOIN athlete a ON a.id = l.athlete_id WHERE l.result_id=%s",
        (new_club,),
    ).fetchone()
    assert linked == ("presumed",)
    assert dict(con.execute("SELECT name_raw, is_sber FROM club").fetchall()) == {"Айсберг-Ран": False, "Сбер-Север": True}
    assert con.execute("SELECT employee_status FROM athlete WHERE id=%s", (stale,)).fetchone() == ("presumed",)
    flags = con.execute("SELECT entity_id FROM audit_log WHERE action='club_pattern_flag'").fetchall()
    assert flags == [(stale,)]
    assert club_rerun.rerun_detector(con, None)["athletes_flagged"] == 0
    assert con.execute("SELECT count(*) FROM audit_log WHERE action='club_detector_rerun'").fetchone() == (2,)


def test_rerun_picks_up_added_include_pattern(con):
    con.execute("DELETE FROM result WHERE id > 3")
    row = add_result(con, "Громов Артём", "Спорт-Банк", birth_year=1992)
    assert club_rerun.rerun_detector(con, None)["rows_linked"] == 0
    con.execute("INSERT INTO club_pattern(kind, match, pattern) VALUES ('include', 'substring', 'спорт-банк')")
    assert club_rerun.rerun_detector(con, None)["rows_linked"] == 1
    assert con.execute("SELECT count(*) FROM result_athlete WHERE result_id=%s", (row,)).fetchone() == (1,)


@pytest.mark.asyncio
async def test_flagged_athlete_is_in_queue_beyond_top_n_and_flag_clears_on_decision(con, imported_url):
    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

    from app.core.database import async_postgres_url
    from app.modules.rating.recalculation import confirm_athlete_employee, get_unverified_queue

    con.execute("DELETE FROM result WHERE id > 3")
    stale = con.execute(
        """INSERT INTO athlete(display_name, name_key, gender, birth_year, club, employee_status)
           VALUES ('Старый Иван','иван старый','M',1970,'Айсберг-Ран','presumed') RETURNING id"""
    ).fetchone()[0]
    result = add_result(con, "Старый Иван", "Айсберг-Ран", birth_year=1970)
    con.execute("INSERT INTO result_athlete VALUES (%s,%s)", (result, stale))
    club_rerun.rerun_detector(con, None)
    assert con.execute("SELECT review_reason FROM athlete WHERE id=%s", (stale,)).fetchone() == ("club_pattern_excluded",)
    con.commit()

    engine = create_async_engine(async_postgres_url(imported_url))
    try:
        async with AsyncSession(engine) as session:
            queue = await get_unverified_queue(session, top_n=1)
            assert [r["athlete_id"] for r in queue if r["review_reason"]] == [stale]
            await confirm_athlete_employee(session, stale, None, "ok")
            assert stale not in [r["athlete_id"] for r in await get_unverified_queue(session, top_n=1)]
    finally:
        await engine.dispose()
    assert con.execute("SELECT review_reason FROM athlete WHERE id=%s", (stale,)).fetchone() == (None,)
