"""Ошибки записи rating_entry / rating_snapshot не глушатся и откатывают пересчёт."""

import pytest

from app.modules.rating.recalculation import recalculate_rating_sync


class FakeCursor:
    def __init__(self, fail_on):
        self.fail_on = fail_on
        self.statements = []

    def execute(self, sql, params=None):
        self._record(sql)

    def executemany(self, sql, rows):
        self._record(sql)

    def _record(self, sql):
        self.statements.append(" ".join(sql.split()))
        if self.fail_on in sql:
            raise RuntimeError(f"boom: {self.fail_on}")

    def fetchall(self):
        return []

    def fetchone(self):
        return None


class FakeConnection:
    def __init__(self, fail_on):
        self.cursor_obj = FakeCursor(fail_on)
        self.commits = 0

    def cursor(self):
        return self.cursor_obj

    def commit(self):
        self.commits += 1


@pytest.mark.parametrize(
    "table", ["INSERT INTO rating_snapshot", "INSERT INTO rating_entry", "DELETE FROM rating_snapshot"]
)
def test_rating_write_failure_propagates_and_does_not_commit(table):
    conn = FakeConnection(table)
    with pytest.raises(RuntimeError, match="boom"):
        recalculate_rating_sync(conn, commit=True, affected_sports={"run"})
    assert conn.commits == 0


def test_rating_recalculation_commits_when_writes_succeed():
    conn = FakeConnection("never-matches")
    summary = recalculate_rating_sync(conn, commit=True, affected_sports={"run"})
    assert summary["athletes_rated"] == 0
    assert conn.commits == 1
    assert any(
        "INSERT INTO rating_snapshot" in s or "DELETE FROM rating_snapshot" in s for s in conn.cursor_obj.statements
    )
