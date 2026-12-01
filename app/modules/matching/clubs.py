"""Детектор клуба Сбера по паттернам из БД (SPEC §8.1)."""
from __future__ import annotations

import time

from parser_running.normalize import club_matcher, translit
from parser_running.normalize import is_sber_club as match_sber_club

CACHE_TTL_S = 30.0
_cache: dict = {"at": 0.0, "patterns": None}

CLUB_STATS_SQL = """
    SELECT r.club_raw AS club, count(*) AS rows, count(DISTINCT l.athlete_id) AS athletes
    FROM result r LEFT JOIN result_athlete l ON l.result_id = r.id
    WHERE r.is_anonymized IS NOT TRUE AND r.club_raw IS NOT NULL AND btrim(r.club_raw) <> ''
    GROUP BY r.club_raw
"""


def invalidate() -> None:
    """Сбрасывает кэш паттернов этого процесса."""
    _cache["patterns"] = None


def load_patterns(con) -> tuple[tuple[str, str, str], ...]:
    """Паттерны из club_pattern с коротким кэшем в процессе."""
    now = time.monotonic()
    if _cache["patterns"] is not None and now - _cache["at"] < CACHE_TTL_S:
        return _cache["patterns"]
    rows = con.execute("SELECT kind, match, pattern FROM club_pattern ORDER BY id").fetchall()
    _cache["patterns"] = tuple((r[0], r[1], r[2]) for r in rows)
    _cache["at"] = now
    return _cache["patterns"]


def fetch_patterns() -> tuple[tuple[str, str, str], ...]:
    """Паттерны из БД на отдельном коротком соединении для кода без открытого соединения."""
    import psycopg

    from app.config import DATABASE_URL, normalize_postgres_url

    with psycopg.connect(normalize_postgres_url(DATABASE_URL)) as con:
        return load_patterns(con)


def is_sber_club(con, *names: str | None) -> bool:
    """Клуб Сбера по паттернам из БД."""
    return match_sber_club(*names, patterns=load_patterns(con))


def split_clubs(stats, patterns) -> dict[str, list[dict]]:
    """Делит клубы на сработавшие и «почти попавшие» (есть «сб»/«sb», но детектор не сработал, и не стоп-лист)."""
    full = club_matcher(tuple(patterns))
    include_only = club_matcher(tuple(p for p in patterns if p[0] == "include"))
    matched, near = [], []
    for row in sorted(stats, key=lambda r: (-r["rows"], r["club"])):
        item = {"club": row["club"], "rows": row["rows"], "athletes": row["athletes"]}
        if full((row["club"],)):
            matched.append(item)
        elif "sb" in translit(row["club"]) and not include_only((row["club"],)):
            near.append(item)
    return {"matched": matched, "near_misses": near}
