"""SQL сопоставления строк протоколов со спортсменами (синхронный psycopg, внутри транзакции вызывающего)."""

from __future__ import annotations

from typing import Any

from psycopg.types.json import Jsonb

from app.core.names import split_fio
from app.core.setting_specs import SETTING_SPECS
from app.modules.matching.matcher import MAX_CANDIDATES, Candidate, RowInfo, Score, name_tokens, search_keys
from app.modules.rating.calculator import SPORT_SQL
from parser_running.normalize import translit

SPORT_OF_RESULT_SQL = SPORT_SQL

CANDIDATES_SQL = """
WITH hits AS (
    SELECT a.id, greatest(similarity(a.name_key, %(k1)s), similarity(a.name_key, %(k2)s)) AS sim
    FROM athlete a
    WHERE (a.name_key %% %(k1)s OR a.name_key %% %(k2)s) AND {filters}
    UNION ALL
    SELECT a.id, greatest(similarity(al.name_key, %(k1)s), similarity(al.name_key, %(k2)s))
    FROM athlete_alias al JOIN athlete a ON a.id = al.athlete_id
    WHERE (al.name_key %% %(k1)s OR al.name_key %% %(k2)s) AND {filters}
), top AS (
    SELECT id, max(sim) AS sim FROM hits GROUP BY id ORDER BY max(sim) DESC, id LIMIT %(limit)s
)
SELECT a.id, a.display_name, a.first_name, a.last_name, a.middle_name, a.gender, a.birth_date, a.birth_year,
       a.city, COALESCE((SELECT array_agg(al.full_name) FROM athlete_alias al WHERE al.athlete_id = a.id), '{{}}'),
       a.club
FROM top JOIN athlete a ON a.id = top.id
ORDER BY top.sim DESC, a.id
"""

CANDIDATE_FILTERS = """
    (%(gender)s::text IS NULL OR a.gender IS NULL OR a.gender = %(gender)s::text)
    AND (%(low)s::int IS NULL OR COALESCE(extract(year FROM a.birth_date)::int, a.birth_year) IS NULL
         OR COALESCE(extract(year FROM a.birth_date)::int, a.birth_year) BETWEEN %(low)s::int AND %(high)s::int)
"""

LINK_SQL = """
INSERT INTO result_athlete(result_id, athlete_id, status, score, decided_by, decided_at)
VALUES (%s, %s, %s, %s, %s, CASE WHEN %s::int IS NULL THEN NULL ELSE now() END)
ON CONFLICT (result_id) DO NOTHING
"""

RESOLVE_PROPOSAL_SQL = """
UPDATE link_proposal SET status = 'resolved', decision = %s, updated_at = now()
WHERE result_id = %s AND status <> 'resolved'
"""

PROPOSAL_SQL = f"""
INSERT INTO link_proposal(result_id, sport, candidates)
VALUES (%s, (SELECT {SPORT_OF_RESULT_SQL} FROM result r JOIN race ra ON ra.id = r.race_id
             JOIN competition c ON c.id = ra.competition_id WHERE r.id = %s), %s)
ON CONFLICT (result_id) DO UPDATE SET status = 'pending', candidates = excluded.candidates,
    updated_at = now(), decided_by = NULL, decided_at = NULL, decision = NULL
WHERE link_proposal.status <> 'resolved'
"""

PRESUMED_SQL = """
INSERT INTO athlete(display_name, name_key, gender, birth_year, city, region, club, employee_status,
                    last_name, first_name, middle_name)
VALUES (%s, %s, %s, %s, %s, %s, %s, 'presumed', %s, %s, %s) RETURNING id
"""

REJECTED_SQL = """
SELECT result_id, candidates FROM link_proposal
WHERE status = 'rejected' AND (%(ids)s::bigint[] IS NULL OR result_id = ANY(%(ids)s::bigint[]))
"""

NAME_SOURCES_SQL = """
SELECT display_name, last_name FROM athlete WHERE id = ANY(%(ids)s::bigint[])
UNION ALL SELECT full_name, NULL FROM athlete_alias WHERE athlete_id = ANY(%(ids)s::bigint[])
"""

UNLINKED_RESULTS_SQL = """
SELECT r.id, r.full_name_raw, r.gender, r.age, r.birth_year, r.birth_date, r.city, r.region, r.club_raw,
       extract(year FROM c.date_begin)::int, r.age_group, ra.name
FROM result r
JOIN race ra ON ra.id = r.race_id
JOIN competition c ON c.id = ra.competition_id
WHERE r.is_anonymized IS NOT TRUE AND r.duplicate_of IS NULL AND ra.race_type = 'individual'
  AND ra.superseded_by_race_id IS NULL AND r.full_name_raw IS NOT NULL
  AND NOT EXISTS (SELECT 1 FROM result_athlete l WHERE l.result_id = r.id)
  {patterns_clause}
  AND (%(since)s::timestamptz IS NULL OR r.created_at >= %(since)s::timestamptz
       OR EXISTS (SELECT 1 FROM link_proposal p WHERE p.result_id = r.id AND p.status = 'pending'))
ORDER BY r.id
"""

UNLINKED_MEMBERS_SQL = """
SELECT m.id, m.full_name_raw, m.gender, m.birth_year, m.club_raw, extract(year FROM c.date_begin)::int
FROM relay_member m
JOIN result r ON r.id = m.result_id
JOIN race ra ON ra.id = r.race_id
JOIN competition c ON c.id = ra.competition_id
WHERE m.athlete_id IS NULL AND m.is_anonymized IS NOT TRUE AND r.is_anonymized IS NOT TRUE
  AND ra.superseded_by_race_id IS NULL
  {patterns_clause}
  AND (%(since)s::timestamptz IS NULL OR r.created_at >= %(since)s::timestamptz)
ORDER BY m.id
"""

SPORTS_SQL = f"""
SELECT DISTINCT {SPORT_OF_RESULT_SQL} FROM result r JOIN race ra ON ra.id = r.race_id
JOIN competition c ON c.id = ra.competition_id WHERE r.id = ANY(%s::bigint[])
"""


def number_setting(value: Any, default: float) -> float:
    if isinstance(value, dict):
        value = value.get("value")
    if isinstance(value, bool) or not isinstance(value, int | float) or not 0 <= value <= 1:
        return default
    return float(value)


def load_thresholds(con) -> tuple[float, float]:
    """Пороги (автопривязка, модерация) из таблицы setting; мусор и отсутствие заменяются значениями по умолчанию."""
    rows = dict(con.execute(
        "SELECT key, value FROM setting WHERE key IN ('match_threshold', 'match_review_threshold')"
    ).fetchall())
    auto = number_setting(rows.get("match_threshold"), SETTING_SPECS["match_threshold"].default)
    review = number_setting(rows.get("match_review_threshold"), SETTING_SPECS["match_review_threshold"].default)
    return auto, min(review, auto)


def find_candidates(con, info: RowInfo, limit: int = MAX_CANDIDATES) -> list[Candidate]:
    keys = search_keys(info.name)
    if not keys:
        return []
    bounds = info.year_window
    params = {
        "k1": keys[0], "k2": keys[-1], "gender": info.gender, "limit": limit,
        "low": bounds[0] if bounds else None, "high": bounds[1] if bounds else None,
    }
    rows = con.execute(CANDIDATES_SQL.format(filters=CANDIDATE_FILTERS), params).fetchall()
    return [
        Candidate(
            athlete_id=row[0], display_name=row[1], first_name=row[2], last_name=row[3], middle_name=row[4],
            gender=row[5], birth_date=row[6], birth_year=row[7], city=row[8], aliases=tuple(row[9] or ()),
            club=row[10],
        )
        for row in rows
    ]


def has_active_link(con, result_id: int) -> bool:
    return con.execute("SELECT 1 FROM result_athlete WHERE result_id = %s", (result_id,)).fetchone() is not None


def link_result(
    con, result_id: int, athlete_id: int, score: float | None, *, status: str = "auto", decided_by: int | None = None,
) -> bool:
    cursor = con.execute(LINK_SQL, (result_id, athlete_id, status, score, decided_by, decided_by))
    if cursor.rowcount:
        con.execute(RESOLVE_PROPOSAL_SQL, (status, result_id))
    return bool(cursor.rowcount)


def save_proposal(con, result_id: int, scores: list[Score]) -> bool:
    existing = con.execute(
        "SELECT status, candidates FROM link_proposal WHERE result_id = %s", (result_id,)
    ).fetchone()
    if existing:
        status, old = existing
        if status == "resolved":
            return False
        if status == "rejected" and {item.athlete_id for item in scores} <= {item["athlete_id"] for item in old}:
            return False
    con.execute(PROPOSAL_SQL, (result_id, result_id, Jsonb([item.as_json() for item in scores])))
    return True


def rejected_candidates(con, result_ids: list[int] | None = None) -> dict[int, set[int]]:
    """Кандидаты, отклонённые модератором, по результатам: их автопривязка запрещена."""
    rows = con.execute(
        REJECTED_SQL, {"ids": result_ids},
    ).fetchall()
    return {row[0]: {item["athlete_id"] for item in row[1]} for row in rows}


def drop_pending_proposal(con, result_id: int) -> None:
    con.execute("DELETE FROM link_proposal WHERE result_id = %s AND status = 'pending'", (result_id,))


def create_presumed_athlete(con, display_name: str, name_key: str, row: dict[str, Any], year: int | None) -> int:
    return con.execute(PRESUMED_SQL, (
        display_name, name_key, row.get("gender"), year, row.get("city"), row.get("region"), row.get("club_raw"),
        *split_fio(display_name),
    )).fetchone()[0]


def link_member(con, member_id: int, athlete_id: int) -> None:
    con.execute("UPDATE relay_member SET athlete_id = %s, link_status = 'auto' WHERE id = %s", (athlete_id, member_id))


def athlete_name_patterns(con, athlete_ids: list[int]) -> list[str]:
    """LIKE-шаблоны (нижний регистр) по префиксам фамилий: ограничивают поиск строк, подходящих новым спортсменам."""
    prefixes: set[str] = set()
    for display_name, last_name in con.execute(NAME_SOURCES_SQL, {"ids": athlete_ids}).fetchall():
        for token in [last_name.lower()] if last_name else name_tokens(display_name)[:2]:
            if len(token) >= 3:
                prefixes.update((token[:4], translit(token[:4])))
    return sorted(f"%{prefix}%" for prefix in prefixes if prefix)


def _patterns_clause(column: str, patterns: list[str] | None) -> str:
    return f"AND lower({column}) LIKE ANY(%(patterns)s::text[])" if patterns is not None else ""


def unlinked_results(con, patterns: list[str] | None, since: Any = None) -> list[tuple]:
    sql = UNLINKED_RESULTS_SQL.format(patterns_clause=_patterns_clause("r.full_name_raw", patterns))
    return con.execute(sql, {"patterns": patterns, "since": since}).fetchall()


def unlinked_members(con, patterns: list[str] | None, since: Any = None) -> list[tuple]:
    sql = UNLINKED_MEMBERS_SQL.format(patterns_clause=_patterns_clause("m.full_name_raw", patterns))
    return con.execute(sql, {"patterns": patterns, "since": since}).fetchall()


def sports_of_results(con, result_ids: list[int]) -> set[str]:
    if not result_ids:
        return set()
    return {row[0] for row in con.execute(SPORTS_SQL, (result_ids,)).fetchall()}
