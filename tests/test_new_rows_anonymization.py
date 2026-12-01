"""P5: ночная задача сразу обезличивает новые строки not_employee в окне match_window_days."""

import asyncio
from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.modules.privacy import service as privacy_service
from app.modules.privacy.service import _window_days_from_setting, anonymize_new_rows_of_not_employees

NOW = datetime(2026, 12, 10, 4, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("value", "expected"),
    [(None, 30), (14, 14), (0, 0), ({"value": 7}, 7), ("x", 30), (True, 30), (-1, 30), (1.5, 30)],
)
def test_window_setting_parsing(value, expected):
    assert _window_days_from_setting(value) == expected


class Result:
    def __init__(self, values=None, rowcount=0):
        self.values = values or []
        self.rowcount = rowcount

    def scalars(self):
        return self

    def all(self):
        return self.values

    def scalar(self):
        return self.values[0] if self.values else None

    def scalar_one_or_none(self):
        return self.scalar()


class FakeDb:
    def __init__(self, athletes, window=30, fail=()):
        self.athletes = athletes
        self.window = window
        self.fail = set(fail)
        self.updates = []
        self.audits = []


class FakeSession:
    def __init__(self, db):
        self.db = db

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def begin(self):
        return self

    async def execute(self, clause, params=None):
        sql = str(clause)
        if "FROM setting" in sql:
            return Result([self.db.window])
        if "FOR UPDATE" in sql:
            since = self.db.athletes.get(params["athlete_id"])
            return Result([since] if since else [])
        if "SELECT id FROM athlete" in sql:
            ids = sorted(i for i, since in self.db.athletes.items() if since and i > params["after_id"])
            return Result(ids[: params["limit"]])
        if "UPDATE result r" in sql:
            if params["athlete_id"] in self.db.fail:
                raise RuntimeError("boom")
            self.db.updates.append(params)
            return Result(rowcount=3)
        if "INSERT INTO audit_log" in sql:
            self.db.audits.append(params["athlete_id"])
        return Result()


def factory(db):
    return lambda: FakeSession(db)


@pytest.mark.asyncio
async def test_window_start_and_since_are_passed_to_update():
    since = NOW - timedelta(days=3)
    db = FakeDb({1: since}, window=14)

    stats = await anonymize_new_rows_of_not_employees(factory(db), now=NOW)

    assert stats == {"athletes": 1, "rows": 3, "failed": 0}
    assert db.updates == [{"athlete_id": 1, "window_start": NOW - timedelta(days=14), "since": since}]
    assert db.audits == [1]


@pytest.mark.asyncio
async def test_failure_of_one_athlete_does_not_stop_others(caplog):
    db = FakeDb({i: NOW - timedelta(days=1) for i in (1, 2, 3)}, fail={2})
    stats = await anonymize_new_rows_of_not_employees(factory(db), now=NOW)
    assert stats == {"athletes": 2, "rows": 6, "failed": 1}
    assert "athlete 2" in caplog.text


@pytest.mark.asyncio
async def test_batches_cover_all_athletes():
    db = FakeDb({i: NOW for i in range(1, 8)})
    stats = await anonymize_new_rows_of_not_employees(factory(db), now=NOW, batch_size=3)
    assert stats["athletes"] == 7


def test_update_sql_requires_created_after_verdict_inside_window():
    import inspect

    source = inspect.getsource(privacy_service._anonymize_new_rows)
    assert "r.created_at >= :window_start" in source and "r.created_at > :since" in source
    assert "r.is_anonymized IS NOT TRUE" in source


def test_worker_task_runs_at_four_utc():
    from app import worker

    assert worker.anonymize_new_not_employee_rows_task.name == "app.worker.anonymize_new_not_employee_rows_task"
    crons = {p.cron for p in worker.procrastinate_app.periodic_registry.periodic_tasks.values()}
    assert "0 4 * * *" in crons


def run_job(url):
    async def run():
        engine = create_async_engine(url.replace("postgresql:", "postgresql+asyncpg:"))
        try:
            return await anonymize_new_rows_of_not_employees(lambda: AsyncSession(engine))
        finally:
            await engine.dispose()

    return asyncio.run(run())


def test_postgres_new_rows_after_verdict_are_anonymized_old_and_outside_window_are_not(imported_url):
    with psycopg.connect(imported_url) as con:
        con.execute(
            "INSERT INTO result(id, race_id, full_name_raw, gender, birth_year, status, position, chip_time_s, created_at) "
            "VALUES (10, 1, 'Иванова Анна', 'F', 1991, 'FIN', 4, 2700, now() - interval '2 days'), "
            "(11, 1, 'Иванова Анна', 'F', 1991, 'FIN', 5, 2800, now() - interval '40 days'), "
            "(12, 1, 'Иванова Анна', 'F', 1991, 'FIN', 6, 2900, now() - interval '10 days')"
        )
        con.execute("INSERT INTO result_athlete(result_id, athlete_id) VALUES (10, 2), (11, 2), (12, 2)")
        con.execute(
            "UPDATE athlete SET employee_status='not_employee', not_employee_since = now() - interval '5 days' "
            "WHERE id=2"
        )
        con.execute("UPDATE result SET created_at = now() - interval '6 days' WHERE id=2")
        con.commit()

    first = run_job(imported_url)
    second = run_job(imported_url)

    with psycopg.connect(imported_url) as con:
        state = dict(con.execute("SELECT id, is_anonymized FROM result ORDER BY id").fetchall())
        audits = con.execute(
            "SELECT count(*) FROM audit_log WHERE action='anonymize_new_results' AND entity_id=2"
        ).fetchone()[0]
        kept = con.execute("SELECT full_name_raw, position, chip_time_s FROM result WHERE id=10").fetchone()
    assert state[10] is True
    assert not state[2] and not state[11] and not state[12] and not state[1]
    assert first["rows"] == 1 and second["rows"] == 0
    assert audits == 1
    assert kept == ("Участник", 4, 2700)


def test_postgres_created_at_migration_defaults_and_downgrade(postgres_url):
    from tests.conftest import alembic

    alembic(postgres_url, "20261201_20")
    with psycopg.connect(postgres_url) as con:
        con.execute("INSERT INTO source(id, name, base_url, platform) VALUES (1, 's', 'https://e.test', 't')")
        con.execute(
            "INSERT INTO competition(id, source_id, external_id, code, name, date_begin, date_end, location, sport_type, fetched_at) "
            "VALUES (1, 1, 'e', 'e', 'E', '2026-11-01', '2026-11-01', 'c', 'run', now())"
        )
        con.execute(
            "INSERT INTO race(id, competition_id, external_id, name, distance_km_raw, distance_m, distance_type, race_type, place_by, is_final_protocol, total_count) "
            "VALUES (1, 1, 'r', '10 km', 10, 10000, '10k', 'individual', 'chip', true, 1)"
        )
        con.execute("INSERT INTO result(id, race_id, full_name_raw, status) VALUES (1, 1, 'A', 'FIN')")
        con.commit()
    alembic(postgres_url)
    with psycopg.connect(postgres_url) as con:
        created = con.execute("SELECT created_at, now() FROM result WHERE id=1").fetchone()
        nullable = con.execute(
            "SELECT is_nullable FROM information_schema.columns WHERE table_name='result' AND column_name='created_at'"
        ).fetchone()[0]
    assert abs((created[1] - created[0]).total_seconds()) < 600
    assert nullable == "NO"
    alembic(postgres_url, "20261201_20", action="downgrade")
    with psycopg.connect(postgres_url) as con:
        assert not con.execute(
            "SELECT 1 FROM information_schema.columns WHERE table_name='result' AND column_name='created_at'"
        ).fetchone()
