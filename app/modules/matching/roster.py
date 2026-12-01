"""Сопоставление строки импортируемого списка спортсменов с существующими карточками (SPEC v1.3 §8.5)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import text

from app.core.setting_specs import SETTING_SPECS
from app.modules.matching.matcher import (
    MAX_CANDIDATES,
    Candidate,
    Decision,
    RowInfo,
    decide,
    rank_candidates,
    search_keys,
)
from app.modules.matching.repository import number_setting

CANDIDATES_SQL = """
WITH hits AS (
    SELECT a.id, greatest(similarity(a.name_key, :k1), similarity(a.name_key, :k2)) AS sim
    FROM athlete a
    WHERE (a.name_key % :k1 OR a.name_key % :k2) AND {filters}
    UNION ALL
    SELECT a.id, greatest(similarity(al.name_key, :k1), similarity(al.name_key, :k2))
    FROM athlete_alias al JOIN athlete a ON a.id = al.athlete_id
    WHERE (al.name_key % :k1 OR al.name_key % :k2) AND {filters}
), top AS (
    SELECT id, max(sim) AS sim FROM hits GROUP BY id ORDER BY max(sim) DESC, id LIMIT :limit
)
SELECT a.id, a.display_name, a.first_name, a.last_name, a.middle_name, a.gender, a.birth_date, a.birth_year,
       a.city, COALESCE((SELECT array_agg(al.full_name) FROM athlete_alias al WHERE al.athlete_id = a.id), '{{}}')
FROM top JOIN athlete a ON a.id = top.id
ORDER BY top.sim DESC, a.id
"""

CANDIDATE_FILTERS = """
    (CAST(:gender AS text) IS NULL OR a.gender IS NULL OR a.gender = CAST(:gender AS text))
    AND (CAST(:low AS int) IS NULL OR COALESCE(extract(year FROM a.birth_date)::int, a.birth_year) IS NULL
         OR COALESCE(extract(year FROM a.birth_date)::int, a.birth_year)
            BETWEEN CAST(:low AS int) AND CAST(:high AS int))
"""

SETTINGS_SQL = "SELECT key, value FROM setting WHERE key IN ('match_threshold', 'match_review_threshold')"


async def load_thresholds(session) -> tuple[float, float]:
    rows = dict((await session.execute(text(SETTINGS_SQL))).all())
    auto = number_setting(rows.get("match_threshold"), SETTING_SPECS["match_threshold"].default)
    review = number_setting(rows.get("match_review_threshold"), SETTING_SPECS["match_review_threshold"].default)
    return auto, min(review, auto)


async def find_candidates(session, info: RowInfo) -> list[Candidate]:
    keys = search_keys(info.name)
    if not keys:
        return []
    bounds = info.year_window
    params: dict[str, Any] = {
        "k1": keys[0], "k2": keys[-1], "gender": info.gender, "limit": MAX_CANDIDATES,
        "low": bounds[0] if bounds else None, "high": bounds[1] if bounds else None,
    }
    rows = (await session.execute(text(CANDIDATES_SQL.format(filters=CANDIDATE_FILTERS)), params)).all()
    return [
        Candidate(
            athlete_id=row[0], display_name=row[1], first_name=row[2], last_name=row[3], middle_name=row[4],
            gender=row[5], birth_date=row[6], birth_year=row[7], city=row[8], aliases=tuple(row[9] or ()),
        )
        for row in rows
    ]


async def match_roster_row(session, info: RowInfo, thresholds: tuple[float, float]) -> Decision:
    """auto — обновить карточку, pending — неоднозначно (не создавать дубль), none — создать нового."""
    return decide(info, rank_candidates(info, await find_candidates(session, info)), *thresholds)
