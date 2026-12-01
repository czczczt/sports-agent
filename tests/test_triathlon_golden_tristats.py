"""Golden триатлона: реальное распределение времён IronStar Сириус Half 2026 (TriStats, без имён и id).

TriStats не публикует очки за гонку (только Elo и сумму рейтинга), поэтому эталон строится
по их опубликованным правилам (tristats.ru/rules/rating): (Rmax*(1-(Ta-Tl)/Tl)+Bmed+Bgr)*Kchamp*Kdist
в группе = дивизион (пол+возраст), Bmed = 2 очка за минуту преимущества над медианой.
В нашей версии Bgr и Kdist исключены (SPEC v1.3 §9.3), поэтому эталон считается при Bgr=0, Kdist=1.
"""
import json
import statistics
from pathlib import Path

from app.modules.rating.calculator import _calculate_score
from app.modules.rating.group_stats import build_group_stats, pick_group_stats

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "tristats_golden_sirius_half_2026.json").read_text())
RMAX_HALF = 5000.0
TOLERANCE = 0.5


def _reference(rows):
    by_group = {}
    for row in rows:
        by_group.setdefault(row["age_group"], []).append(row["time_s"])
    expected = []
    for row in rows:
        times = by_group[row["age_group"]]
        leader, median = min(times), statistics.median(times)
        bmed = 2 * max(0.0, (median - row["time_s"]) / 60)
        expected.append(max(0.0, RMAX_HALF * (1 - (row["time_s"] - leader) / leader) + bmed))
    return expected


def _ours(rows):
    stats = build_group_stats(
        (1, row["sex"], row["age_group"], "FIN", None, row["time_s"]) for row in rows
    )
    points = []
    for row in rows:
        label, group = pick_group_stats(stats, "triathlon", 1, row["sex"], row["age_group"])
        value, reason, breakdown = _calculate_score(
            status="FIN", duplicate_of=None, gender=row["sex"], distance_class=FIXTURE["distance_class"],
            event_date="2026-10-03", chip_time_s=row["time_s"], sport="triathlon",
            leader_time_s=group["leader_time_s"], median_time_s=group["median_time_s"],
            special=FIXTURE["special"], group=label, group_size=group["group_size"],
        )
        assert reason is None
        assert breakdown["bgr"] == 1.0 and breakdown["kdist"] == 1.0
        points.append(value)
    return points


def test_fixture_is_anonymous_and_complete():
    assert len(FIXTURE["rows"]) == 510
    assert {key for row in FIXTURE["rows"] for key in row} == {"row", "sex", "age_group", "time_s"}


def test_points_match_tristats_rules_without_bgr_and_kdist():
    rows = FIXTURE["rows"]
    deviations = [abs(ours - ref) for ours, ref in zip(_ours(rows), _reference(rows), strict=True)]
    assert max(deviations) <= TOLERANCE


def test_group_winner_gets_rmax_plus_median_bonus():
    rows = FIXTURE["rows"]
    group = [row for row in rows if row["age_group"] == "M30-34"]
    winner = min(group, key=lambda row: row["time_s"])
    median = statistics.median(row["time_s"] for row in group)
    expected = RMAX_HALF + 2 * (median - winner["time_s"]) / 60
    index = rows.index(winner)
    assert abs(_ours(rows)[index] - expected) <= TOLERANCE
