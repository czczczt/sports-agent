"""Отложенное обезличивание исключённых из рейтинга (grace от excluded_at) без БД."""

from datetime import UTC, datetime, timedelta

import pytest

from app.modules.privacy import service as privacy_service
from app.modules.privacy.service import (
    anonymize_overdue_not_employees,
    not_employee_transition_action,
)

NOW = datetime(2026, 12, 10, 3, 30, tzinfo=UTC)


class Scalars:
    def __init__(self, values):
        self.values = values

    def all(self):
        return self.values


class Result:
    def __init__(self, values=None, rowcount=0):
        self.values = values or []
        self.rowcount = rowcount

    def scalars(self):
        return Scalars(self.values)

    def scalar_one_or_none(self):
        return self.values[0] if self.values else None


class FakeDb:
    def __init__(self, athletes, fail_ids=()):
        self.athletes = athletes
        self.fail_ids = set(fail_ids)
        self.anonymized = {}
        self.audits = []
        self.committed = []
        self.sql = []

    def overdue(self, cutoff):
        return sorted(i for i, excluded_at in self.athletes.items() if excluded_at is not None and excluded_at <= cutoff)


class FakeSession:
    def __init__(self, db):
        self.db = db
        self.pending = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def begin(self):
        return self

    async def execute(self, clause, params=None):
        sql = str(clause)
        self.db.sql.append(sql)
        if "SELECT id FROM athlete" in sql and "FOR UPDATE" not in sql:
            ids = [i for i in self.db.overdue(params["cutoff"]) if i > params["after_id"]]
            return Result(ids[: params["limit"]])
        if "FOR UPDATE" in sql:
            aid = params["athlete_id"]
            return Result([aid] if aid in self.db.overdue(params["cutoff"]) else [])
        if "UPDATE result r" in sql:
            aid = params["athlete_id"]
            if aid in self.db.fail_ids:
                raise RuntimeError("boom")
            rows = 0 if aid in self.db.anonymized else 2
            self.pending.append(aid)
            return Result(rowcount=rows)
        if "INSERT INTO audit_log" in sql:
            self.db.audits.append(params["athlete_id"])
        return Result()


def factory(db):
    return lambda: FakeSession(db)


def days_ago(n):
    return NOW - timedelta(days=n)


@pytest.mark.asyncio
async def test_only_athletes_past_grace_are_anonymized():
    db = FakeDb({1: days_ago(8), 2: days_ago(7), 3: days_ago(6), 4: None})
    stats = await anonymize_overdue_not_employees(factory(db), grace_days=7, now=NOW)
    assert stats == {"athletes": 2, "rows": 4, "failed": 0}
    assert db.audits == [1, 2]


@pytest.mark.asyncio
async def test_clock_is_excluded_at_not_status():
    db = FakeDb({1: days_ago(30)})
    await anonymize_overdue_not_employees(factory(db), grace_days=7, now=NOW)
    selects = [q for q in db.sql if "SELECT id FROM athlete" in q]
    assert selects and all("excluded_at IS NOT NULL AND excluded_at <= :cutoff" in q for q in selects)
    assert not any("employee_status" in q or "not_employee_since" in q for q in db.sql)


@pytest.mark.asyncio
async def test_restored_athlete_is_not_anonymized():
    db = FakeDb({1: days_ago(30)})
    db.athletes[1] = None
    stats = await anonymize_overdue_not_employees(factory(db), grace_days=7, now=NOW)
    assert stats["athletes"] == 0 and db.audits == []


@pytest.mark.asyncio
async def test_failure_of_one_athlete_does_not_stop_others(caplog):
    db = FakeDb({i: days_ago(10) for i in (1, 2, 3)}, fail_ids={2})
    stats = await anonymize_overdue_not_employees(factory(db), grace_days=7, now=NOW)
    assert stats == {"athletes": 2, "rows": 4, "failed": 1}
    assert db.audits == [1, 3]
    assert "athlete 2" in caplog.text


@pytest.mark.asyncio
async def test_all_overdue_processed_across_batches_and_rerun_is_idempotent():
    db = FakeDb({i: days_ago(9) for i in range(1, 8)})
    first = await anonymize_overdue_not_employees(factory(db), grace_days=7, now=NOW, batch_size=3)
    assert first["athletes"] == 7
    db.anonymized = {i: True for i in range(1, 8)}
    db.audits.clear()
    second = await anonymize_overdue_not_employees(factory(db), grace_days=7, now=NOW, batch_size=3)
    assert second == {"athletes": 7, "rows": 0, "failed": 0}
    assert db.audits == []


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ("presumed", "former", "not_employee_marked"),
        (None, "former", "not_employee_marked"),
        ("former", "former", None),
        ("former", "confirmed", "not_employee_cancelled"),
        ("former", "presumed", "not_employee_cancelled"),
        ("confirmed", "presumed", None),
        ("former", None, None),
    ],
)
def test_transition_action(old, new, expected):
    assert not_employee_transition_action(old, new) == expected


def test_default_grace_is_seven_days():
    assert privacy_service.NOT_EMPLOYEE_ANONYMIZE_GRACE_DAYS == 7
