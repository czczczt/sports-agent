"""Перезапуск детектора клуба по всем необезличенным строкам после правки паттернов (SPEC §8.1)."""
from __future__ import annotations

import json
from typing import Any

from app.modules.matching import clubs
from app.pipeline.collection_repository import _link_athlete
from parser_running.normalize import club_matcher

REVIEW_REASON = "club_pattern_excluded"

ORPHAN_CANDIDATES_SQL = """
    SELECT a.id, a.club, a.review_reason, array_agg(DISTINCT r.club_raw) FILTER (WHERE r.club_raw IS NOT NULL)
    FROM athlete a
    JOIN result_athlete l ON l.athlete_id = a.id
    JOIN result r ON r.id = l.result_id AND r.is_anonymized IS NOT TRUE
    WHERE a.employee_status = 'presumed' AND a.club IS NOT NULL
      AND NOT EXISTS (SELECT 1 FROM app_user u WHERE u.athlete_id = a.id)
    GROUP BY a.id, a.club, a.review_reason
"""

UNLINKED_SQL = """
    SELECT r.id, r.full_name_raw, r.gender, r.birth_year, r.age, r.club_raw, r.city, r.region,
           EXTRACT(year FROM c.date_begin)::int
    FROM result r
    JOIN race ra ON ra.id = r.race_id AND ra.race_type = 'individual'
    JOIN competition c ON c.id = ra.competition_id
    WHERE r.is_anonymized IS NOT TRUE AND r.club_raw = ANY(%s)
      AND NOT EXISTS (SELECT 1 FROM result_athlete l WHERE l.result_id = r.id)
"""


def _audit(con, user_id, action, entity, entity_id, diff) -> None:
    con.execute(
        "INSERT INTO audit_log(user_id, action, entity, entity_id, diff) VALUES (%s,%s,%s,%s,%s::jsonb)",
        (user_id, action, entity, entity_id, json.dumps(diff, ensure_ascii=False)),
    )


def rerun_detector(con, user_id: int | None = None) -> dict[str, Any]:
    """Пересчитывает club.is_sber, привязывает строки без связи, помечает спортсменов без оснований «Сбера»."""
    clubs.invalidate()
    patterns = clubs.load_patterns(con)
    match = club_matcher(patterns)
    names = [r[0] for r in con.execute(
        "SELECT DISTINCT club_raw FROM result WHERE is_anonymized IS NOT TRUE AND club_raw IS NOT NULL").fetchall()]
    matching = [n for n in names if match((n,))]

    club_flips = [(match((name,)), club_id) for club_id, name, flag in
                  con.execute("SELECT id, name_raw, is_sber FROM club").fetchall() if match((name,)) != flag]
    if club_flips:
        con.cursor().executemany("UPDATE club SET is_sber = %s WHERE id = %s", club_flips)

    linked = 0
    for result_id, name, gender, birth_year, age, club_raw, city, region, year in (
        con.execute(UNLINKED_SQL, (matching,)).fetchall() if matching else []
    ):
        row = {"full_name_raw": name, "gender": gender, "birth_year": birth_year, "age": age,
               "club_raw": club_raw, "city": city, "region": region}
        _link_athlete(con, result_id, row, year)
        linked += con.execute("SELECT 1 FROM result_athlete WHERE result_id=%s", (result_id,)).fetchone() is not None

    flagged, restored = [], []
    for athlete_id, athlete_club, reason, result_clubs in con.execute(ORPHAN_CANDIDATES_SQL).fetchall():
        has_evidence = any(match((c,)) for c in [athlete_club, *(result_clubs or [])])
        if not has_evidence and reason is None:
            flagged.append(athlete_id)
            _audit(con, user_id, "club_pattern_flag", "athlete", athlete_id,
                   {"reason": "club no longer matches Sber patterns", "club": athlete_club})
        elif has_evidence and reason == REVIEW_REASON:
            restored.append(athlete_id)
    if flagged:
        con.execute("UPDATE athlete SET review_reason = %s WHERE id = ANY(%s)", (REVIEW_REASON, flagged))
    if restored:
        con.execute("UPDATE athlete SET review_reason = NULL WHERE id = ANY(%s)", (restored,))

    summary = {"matching_clubs": len(matching), "clubs_updated": len(club_flips),
               "rows_linked": linked, "athletes_flagged": len(flagged),
               "athletes_restored": len(restored)}
    _audit(con, user_id, "club_detector_rerun", "club_pattern", None, summary)
    return summary
