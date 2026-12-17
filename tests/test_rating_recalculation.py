"""Статистика групп (SPEC v1.3 §9.3) и сквозной sync-пересчёт на фейковом курсоре."""
import json
from datetime import date

from app.modules.rating.group_stats import build_group_stats, normalize_age_group, pick_group_stats
from app.modules.rating.recalculation import recalculate_rating_sync


def test_normalize_age_group_strips_collapses_and_casefolds():
    assert normalize_age_group("  M  30-34 ") == "m 30-34"
    assert normalize_age_group("   ") is None
    assert normalize_age_group(None) is None


def test_group_stats_age_group_and_gender_fallback():
    rows = [
        (1, "M", "30-34", "FIN", None, 100.0),
        (1, "M", " 30-34 ", "FIN", None, 120.0),
        (1, "M", "30-34", "FIN", None, 140.0),
        (1, "M", "35-39", "FIN", None, 90.0),
        (1, "M", None, "FIN", None, 200.0),
        (1, "M", "30-34", "FIN", 7, 10.0),
        (1, "M", "30-34", "DNF", None, 5.0),
        (1, "F", "30-34", "FIN", None, 300.0),
    ]
    stats = build_group_stats(rows)

    label, aged = pick_group_stats(stats, "triathlon", 1, "M", "30-34")
    assert label == "M/30-34"
    assert (aged["leader_time_s"], aged["median_time_s"], aged["group_size"]) == (100.0, 120.0, 3)

    label, plain = pick_group_stats(stats, "trail", 1, "M", None)
    assert label == "M"
    assert (plain["leader_time_s"], plain["median_time_s"], plain["group_size"]) == (90.0, 120.0, 5)

    _, ski = pick_group_stats(stats, "ski", 1, "M", "30-34")
    assert ski["group_size"] == 5
    assert stats[(1, "M", None)]["count"] == 5
    assert stats[(1, "F", None)]["leader_time_s"] == 300.0


class FakeCursor:
    def __init__(self, rows):
        self.rows = rows
        self.inserted_scores = []
        self.sports_aggregated = []
        self._last = ""

    def execute(self, sql, params=None):
        self._last = " ".join(sql.split())
        if "FROM athlete a JOIN ( SELECT link.athlete_id" in self._last:
            self.sports_aggregated.append(params[2])

    def executemany(self, sql, rows):
        if "INSERT INTO rating_score" in sql:
            self.inserted_scores = list(rows)

    def fetchall(self):
        if "FROM result r JOIN race ra" in self._last:
            return self.rows
        return []

    def fetchone(self):
        return None


class FakeConnection:
    def __init__(self, rows):
        self.cursor_obj = FakeCursor(rows)

    def cursor(self):
        return self.cursor_obj

    def commit(self):
        pass


def _row(rid, gender, chip, age_group, duplicate_of=None, race_id=1):
    return (
        rid, race_id, "FIN", duplicate_of, gender, chip, None, None, None, None,
        None, None, "triathlon", "olympic", None, False, "regular", date(2026, 6, 1), age_group, False, False,
    )


def test_sync_recalculation_scores_triathlon_by_age_group_and_skips_duplicates():
    rows = [
        _row(1, "M", 3600.0, "30-34"),
        _row(2, "M", 4200.0, "30-34"),
        _row(3, "M", 3000.0, "35-39"),
        _row(4, "M", 1000.0, "30-34", duplicate_of=1),
        _row(5, "M", 5000.0, None),
    ]
    conn = FakeConnection(rows)
    summary = recalculate_rating_sync(conn, as_of=date(2026, 11, 20), commit=False)

    assert set(summary["sports"]) == {"run", "ski", "triathlon", "trail"}
    assert sorted(item for item in conn.cursor_obj.sports_aggregated if len(item) == 1) == [
        ["run"], ["trail"], ["triathlon"],
    ]
    breakdowns = {row[0]: json.loads(row[4]) for row in conn.cursor_obj.inserted_scores}
    assert breakdowns[1]["group"] == "M/30-34" and breakdowns[1]["group_size"] == 2
    assert breakdowns[1]["leader_time_s"] == 3600.0
    assert breakdowns[3]["group_size"] == 1 and breakdowns[3]["leader_time_s"] == 3000.0
    assert breakdowns[5]["group"] == "M" and breakdowns[5]["group_size"] == 4
    assert breakdowns[5]["leader_time_s"] == 3000.0
    assert breakdowns[4]["reason"] == "duplicate"
