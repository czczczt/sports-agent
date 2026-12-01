"""Бывшие тихие except: ошибки БД не глушатся, остальные сбои логируются."""

import logging
from datetime import date
from pathlib import Path

import pytest

from app import agent_review
from app.modules.rating.recalculation import get_top_n_setting, recalculate_rating_sync
from app.modules.rating.repository import RatingRepository


class _Scalar:
    def __init__(self, value):
        self.value = value

    def scalar(self):
        return self.value


class _Session:
    def __init__(self, value=None, error=None):
        self.value, self.error = value, error

    async def execute(self, query):
        if self.error:
            raise self.error
        return _Scalar(self.value)


@pytest.mark.asyncio
async def test_top_n_setting_propagates_db_errors():
    with pytest.raises(RuntimeError, match="db down"):
        await get_top_n_setting(_Session(error=RuntimeError("db down")))


@pytest.mark.asyncio
async def test_top_n_setting_logs_and_falls_back_on_bad_value(caplog):
    with caplog.at_level(logging.WARNING):
        assert await get_top_n_setting(_Session(value={"value": "abc"})) == 10
    assert "top_n_verify" in caplog.text


@pytest.mark.asyncio
async def test_top_n_setting_reads_value():
    assert await get_top_n_setting(_Session(value={"value": 20})) == 20
    assert await get_top_n_setting(_Session(value="15")) == 15


class _Cursor:
    def __init__(self, rl_exists):
        self.rl_exists = rl_exists
        self.statements = []
        self.params = {}
        self._last = ""

    def execute(self, sql, params=None):
        self._last = " ".join(sql.split())
        self.statements.append(self._last)
        self.params[self._last] = params

    def executemany(self, sql, rows):
        self.statements.append(" ".join(sql.split()))

    def fetchall(self):
        return [(1, 5.0)] if "FROM rl_points" in self._last else []

    def fetchone(self):
        return (self.rl_exists,) if "to_regclass('rl_points')" in self._last else None


class _Connection:
    def __init__(self, rl_exists):
        self.cursor_obj = _Cursor(rl_exists)

    def cursor(self):
        return self.cursor_obj

    def commit(self):
        pass


def test_recalculation_skips_missing_rl_points_without_failing_query(caplog):
    conn = _Connection(rl_exists=False)
    with caplog.at_level(logging.WARNING):
        recalculate_rating_sync(conn, commit=True, affected_sports={"run"})
    assert not any("FROM rl_points" in s for s in conn.cursor_obj.statements)
    assert "rl_points" in caplog.text


@pytest.mark.parametrize(
    "as_of,season",
    [(date(2026, 1, 15), "2025/26"), (date(2025, 7, 1), "2025/26"), (date(2025, 6, 30), "2024/25")],
)
def test_recalculation_reads_rl_points_of_the_ski_season(as_of, season):
    conn = _Connection(rl_exists=True)
    recalculate_rating_sync(conn, as_of=as_of, commit=True, affected_sports={"run"})
    queries = [s for s in conn.cursor_obj.statements if "FROM rl_points" in s]
    assert len(queries) == 1 and "WHERE season = %s" in queries[0]
    assert conn.cursor_obj.params[queries[0]] == (season,)


class _Repo(RatingRepository):
    def __init__(self, exists, rows=()):
        self.exists, self.rows = exists, list(rows)
        self.queries = []

    async def fetchval(self, query, *args):
        return self.exists

    async def fetch(self, query, *args):
        self.queries.append(query)
        return self.rows


@pytest.mark.asyncio
async def test_repository_rl_points_map_checks_table_before_query():
    missing = _Repo(False)
    assert await missing._rl_points_map(date(2026, 2, 1)) == {}
    assert missing.queries == []
    present = _Repo(True, [{"athlete_id": 7, "points": 12}])
    assert await present._rl_points_map(date(2026, 2, 1)) == {7: 12.0}


class _Con:
    def __init__(self, patches):
        self.patches = patches

    def execute(self, sql, params=None):
        outer = self

        class _R:
            def fetchone(self):
                return ("src.ru", None)

            def fetchall(self):
                return outer.patches

        return _R()


def test_cleanup_logs_bad_patch_and_unlink_failure(caplog, monkeypatch, tmp_path):
    victim = tmp_path / "parser_src.py"
    victim.write_text("x")
    monkeypatch.setattr(Path, "resolve", lambda self: tmp_path / "app" / "agent_review.py")
    real_unlink = Path.unlink

    def failing_unlink(self, *args, **kwargs):
        raise PermissionError("denied")

    monkeypatch.setattr(Path, "unlink", failing_unlink)
    with caplog.at_level(logging.WARNING):
        deleted = agent_review._cleanup_issue_files(_Con([("{not json",), ('{"edits": [{"x": 1}]}',)]), 5)
    monkeypatch.setattr(Path, "unlink", real_unlink)
    assert deleted == []
    assert "patch задачи 5" in caplog.text
    assert "Не удалось удалить файл" in caplog.text


@pytest.mark.asyncio
async def test_rating_snapshot_read_errors_propagate():
    class _Failing(RatingRepository):
        def __init__(self):
            pass

        async def fetch(self, query, *args):
            raise RuntimeError("snapshot read failed")

    with pytest.raises(RuntimeError, match="snapshot read failed"):
        await _Failing().fetch("SELECT 1 FROM rating_snapshot")
