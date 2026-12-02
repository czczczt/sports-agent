"""Сопоставление строк протоколов со спортсменами: привязка при сборе и повторная привязка задним числом."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from app.core.names import norm_name
from app.modules.matching import repository as repo
from app.modules.matching.clubs import is_sber_club
from app.modules.matching.matcher import Decision, decide, is_child_row, rank_candidates, row_info
from app.modules.rating.calculator import _SPORT_GROUP_ALIASES, RATING_SPORTS
from parser_running.normalize import format_display_name

NIGHTLY_LOOKBACK = timedelta(days=3)
RECENT_ATHLETES_SQL = """
SELECT id FROM athlete WHERE created_at >= %s UNION SELECT athlete_id FROM athlete_alias WHERE created_at >= %s
"""


@dataclass
class RelinkStats:
    checked: int = 0
    linked: int = 0
    pending: int = 0
    relay_linked: int = 0
    relay_skipped_no_birth: int = 0
    sports: set[str] = field(default_factory=set)

    def as_dict(self) -> dict[str, Any]:
        return {"checked": self.checked, "linked": self.linked, "pending": self.pending,
                "relay_linked": self.relay_linked,
                "relay_skipped_no_birth": self.relay_skipped_no_birth, "sports": sorted(self.sports)}


def rating_groups(sports: set[str]) -> set[str]:
    """Виды из строк результатов -> группы рейтинга (биатлон считается вместе с лыжами)."""
    groups = {_SPORT_GROUP_ALIASES.get(sport, sport) for sport in sports}
    return {group for group in groups if group in RATING_SPORTS}


def _row_is_sber(con, row: dict[str, Any]) -> bool:
    return is_sber_club(con, row.get("club_raw"))


def _decide_row(
    con, row: dict[str, Any], event_year: int | None, thresholds: tuple[float, float],
    rejected: frozenset[int] | set[int] = frozenset(),
) -> Decision:
    info = row_info(row, event_year, _row_is_sber(con, row))
    if not info.name.strip() or (not info.sber and is_child_row(row, event_year)):
        return Decision("none")
    scores = [item for item in rank_candidates(info, repo.find_candidates(con, info)) if item.athlete_id not in rejected]
    return decide(info, scores, *thresholds)


def _create_presumed(con, row: dict[str, Any], event_year: int | None, created: list[int] | None) -> int | None:
    name = row.get("full_name_raw")
    if not name or row.get("gender") not in {"M", "F"} or not _row_is_sber(con, row):
        return None
    year = row.get("birth_year")
    if year is None and row.get("age") is not None and event_year is not None:
        year = event_year - row["age"]
    athlete_id = repo.create_presumed_athlete(con, format_display_name(name) or name, norm_name(name), row, year)
    if created is not None:
        created.append(athlete_id)
    return athlete_id


def link_individual_result(
    con, result_id: int, row: dict[str, Any], event_year: int | None,
    thresholds: tuple[float, float] | None = None, created: list[int] | None = None,
) -> int | None:
    """Привязывает строку к спортсмену, кладёт спорную привязку в модерацию или создаёт presumed; возвращает athlete_id."""
    if repo.has_active_link(con, result_id):
        return None
    thresholds = thresholds or repo.load_thresholds(con)
    rejected = repo.rejected_candidates(con, [result_id]).get(result_id, set())
    decision = _decide_row(con, row, event_year, thresholds, rejected)
    if decision.action == "auto":
        repo.link_result(con, result_id, decision.best.athlete_id, decision.best.score)
        return decision.best.athlete_id
    if decision.action == "pending":
        repo.save_proposal(con, result_id, decision.candidates)
        return None
    repo.drop_pending_proposal(con, result_id)
    athlete_id = None if rejected else _create_presumed(con, row, event_year, created)
    if athlete_id is not None:
        repo.link_result(con, result_id, athlete_id, None)
    return athlete_id


def find_member_athlete(
    con, member: dict[str, Any], event_year: int | None,
    thresholds: tuple[float, float] | None = None, created: list[int] | None = None,
) -> int | None:
    """Спортсмен для участника эстафеты: автопривязка либо новый presumed; спорные случаи остаются без привязки."""
    thresholds = thresholds or repo.load_thresholds(con)
    decision = _decide_row(con, member, event_year, thresholds)
    if decision.action == "auto":
        return decision.best.athlete_id
    if decision.action == "none":
        return _create_presumed(con, member, event_year, created)
    return None


def _result_row(record: tuple) -> dict[str, Any]:
    keys = ("full_name_raw", "gender", "age", "birth_year", "birth_date", "city", "region", "club_raw")
    return {**dict(zip(keys, record[1:9], strict=True)), "age_group": record[10], "race_name": record[11]}


def relink_unlinked(
    con, athlete_ids: list[int] | None = None, *, since: datetime | None = None,
    thresholds: tuple[float, float] | None = None,
) -> RelinkStats:
    """Повторно сопоставляет несвязанные строки и участников эстафет; ограничено именами athlete_ids или датой since."""
    stats = RelinkStats()
    patterns = None
    if athlete_ids is not None:
        patterns = repo.athlete_name_patterns(con, athlete_ids)
        if not patterns:
            return stats
    thresholds = thresholds or repo.load_thresholds(con)
    linked_ids: list[int] = []
    rejected = repo.rejected_candidates(con)
    for record in repo.unlinked_results(con, patterns, since):
        stats.checked += 1
        decision = _decide_row(con, _result_row(record), record[9], thresholds, rejected.get(record[0], set()))
        if decision.action == "auto":
            if repo.link_result(con, record[0], decision.best.athlete_id, decision.best.score):
                stats.linked += 1
                linked_ids.append(record[0])
        elif decision.action == "pending":
            stats.pending += int(repo.save_proposal(con, record[0], decision.candidates))
        else:
            repo.drop_pending_proposal(con, record[0])
    for member_id, name, gender, birth_year, club, year in repo.unlinked_members(con, patterns, since):
        member = {"full_name_raw": name, "gender": gender, "birth_year": birth_year, "club_raw": club}
        stats.checked += 1
        decision = _decide_row(con, member, year, thresholds)
        if decision.action == "auto":
            repo.link_member(con, member_id, decision.best.athlete_id)
            stats.relay_linked += 1
        elif decision.action == "pending" and member["birth_year"] is None:
            stats.relay_skipped_no_birth += 1
    stats.sports = repo.sports_of_results(con, linked_ids)
    return stats


def _merge(left: RelinkStats, right: RelinkStats) -> RelinkStats:
    return RelinkStats(
        left.checked + right.checked, left.linked + right.linked, left.pending + right.pending,
        left.relay_linked + right.relay_linked, left.relay_skipped_no_birth + right.relay_skipped_no_birth,
        left.sports | right.sports,
    )


def nightly_relink(con, now: datetime | None = None) -> RelinkStats:
    """Ночная повторная привязка: недавно созданные спортсмены и алиасы, свежие строки, открытые предложения."""
    since = (now or datetime.now(UTC)) - NIGHTLY_LOOKBACK
    ids = [row[0] for row in con.execute(RECENT_ATHLETES_SQL, (since, since)).fetchall()]
    stats = relink_unlinked(con, ids) if ids else RelinkStats()
    return _merge(stats, relink_unlinked(con, since=since))
