"""Разовая полная повторная привязка: вызывает relink_unlinked без ограничений и пересчитывает затронутые виды."""

from app.modules.matching.service import RelinkStats
from scripts import relink_all


class Conn:
    def __init__(self):
        self.commits = 0

    def commit(self):
        self.commits += 1


def test_relink_all_runs_unbounded_and_recalculates_affected_groups(monkeypatch):
    calls = []
    monkeypatch.setattr(
        relink_all, "relink_unlinked",
        lambda conn, *args, **kwargs: calls.append((args, kwargs)) or RelinkStats(checked=5, linked=2, sports={"biathlon", "run"}),
    )
    monkeypatch.setattr(
        relink_all, "recalculate_rating_sync", lambda conn, affected_sports: calls.append(sorted(affected_sports)),
    )
    conn = Conn()
    summary = relink_all.relink_all(conn)
    assert calls == [((), {}), ["run", "ski"]]
    assert summary["linked"] == 2 and summary["recalculated"] == ["run", "ski"] and conn.commits == 1


def test_relink_all_without_links_skips_recalculation(monkeypatch):
    monkeypatch.setattr(relink_all, "relink_unlinked", lambda conn: RelinkStats(checked=3))
    monkeypatch.setattr(relink_all, "recalculate_rating_sync", lambda *a, **k: (_ for _ in ()).throw(AssertionError))
    assert relink_all.relink_all(Conn())["recalculated"] == []
