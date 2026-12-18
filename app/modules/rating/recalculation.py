"""Compatibility and recalculation entry points for the run-v1 calculator on PostgreSQL.

Schema setup belongs to Alembic. Recalculation operates atomically over PostgreSQL.
"""
from __future__ import annotations

import logging
from bisect import bisect_left
from collections.abc import Sequence
from typing import Any

from app.modules.rating.calculator import (
    _NORMS,
    FORMULA_VERSION,
    RATING_PERIOD_DAYS,
    RATING_SPORTS,
    SPORT_FORMULA_VERSIONS,
    SPORT_SQL,
    _calculate_score,
    _parse_date,
    formula_version_sql,
)
from app.modules.rating.group_stats import build_group_stats, pick_group_stats
from app.modules.rating.periods import ski_season_label
from app.modules.rating.repository import RatingRepository
from app.modules.relays.repository import member_scores_union_sql, replace_member_scores

logger = logging.getLogger(__name__)

__all__ = [
    "FORMULA_VERSION",
    "RATING_PERIOD_DAYS",
    "_NORMS",
    "_calculate_score",
    "_parse_date",
    "confirm_athlete_employee",
    "get_rating_me_row",
    "get_rating_norms",
    "get_rating_page",
    "get_top_n_setting",
    "get_unverified_queue",
    "recalculate_rating_sync",
]


async def get_top_n_setting(session: Any) -> int:
    """Получает настройку глубины топа top_n_verify (по умолчанию 10) из БД или fallback."""
    from sqlalchemy import text

    val = (
        await session.execute(
            text("SELECT value FROM setting WHERE key = 'top_n_verify'")
        )
    ).scalar()
    try:
        if isinstance(val, dict) and "value" in val:
            return int(val["value"])
        if isinstance(val, (int, float)):
            return int(val)
        if isinstance(val, str) and val.isdigit():
            return int(val)
    except (TypeError, ValueError):
        logger.warning("Некорректное значение настройки top_n_verify: %r, используется 10", val)
    return 10


UNVERIFIED_QUEUE_SQL = f"""
    WITH latest_period AS (
        SELECT DISTINCT ON (sport) sport, period_start, period_end
        FROM rating_entry
        WHERE period_type = 'rolling'
          AND (CAST(:sports AS text[]) IS NULL OR sport = ANY(CAST(:sports AS text[])))
        ORDER BY sport, period_end DESC
    ),
    ranked_athletes AS (
        SELECT
            a.id AS athlete_id,
            a.display_name,
            a.first_name,
            a.last_name,
            a.middle_name,
            a.gender,
            a.birth_date,
            a.birth_year,
            a.employee_status,
            a.review_reason,
            re.points,
            re.starts_count,
            re.sport,
            ROW_NUMBER() OVER (
                PARTITION BY re.sport, a.gender
                ORDER BY re.points DESC, re.best_points DESC, re.starts_count DESC, a.id
            ) AS rank
        FROM rating_entry re
        JOIN latest_period lp
          ON lp.sport = re.sport AND lp.period_start = re.period_start AND lp.period_end = re.period_end
        JOIN athlete a ON a.id = re.athlete_id
        WHERE re.period_type = 'rolling'
          AND a.is_hidden = FALSE
          AND a.excluded_at IS NULL
          AND a.employee_status IS DISTINCT FROM 'former'
    )
    (SELECT
        ra.athlete_id,
        ra.display_name,
        ra.first_name,
        ra.last_name,
        ra.middle_name,
        ra.gender,
        ra.birth_date,
        ra.birth_year,
        ra.sport,
        ra.rank,
        ra.points,
        ra.starts_count,
        ra.employee_status,
        ra.review_reason,
        u.id AS linked_user_id,
        u.username AS linked_username,
        u.email AS linked_user_email
    FROM ranked_athletes ra
    LEFT JOIN app_user u ON u.athlete_id = ra.athlete_id
    WHERE (ra.rank <= :top_n OR ra.review_reason IS NOT NULL)
      AND (ra.employee_status IS NULL OR ra.employee_status != 'confirmed'))
    UNION ALL
    (SELECT
        a.id, a.display_name, a.first_name, a.last_name, a.middle_name, a.gender, a.birth_date, a.birth_year,
        fs.sport, 0::bigint, 0::numeric, COALESCE(a.starts_count, 0), a.employee_status, a.review_reason,
        u.id, u.username, u.email
    FROM athlete a
    CROSS JOIN LATERAL (
        SELECT {SPORT_SQL} AS sport
        FROM result_athlete l
        JOIN result r ON r.id = l.result_id
        JOIN race ra ON ra.id = r.race_id
        JOIN competition c ON c.id = ra.competition_id
        WHERE l.athlete_id = a.id
        ORDER BY r.id
        LIMIT 1
    ) fs
    LEFT JOIN app_user u ON u.athlete_id = a.id
    WHERE a.review_reason IS NOT NULL AND a.is_hidden = FALSE
      AND a.excluded_at IS NULL
      AND (a.employee_status IS NULL OR a.employee_status NOT IN ('confirmed', 'former'))
      AND (CAST(:sports AS text[]) IS NULL OR fs.sport = ANY(CAST(:sports AS text[])))
      AND NOT EXISTS (SELECT 1 FROM ranked_athletes x WHERE x.athlete_id = a.id))
    ORDER BY sport, gender, rank
"""


async def get_unverified_queue(
    session: Any,
    top_n: int | None = None,
    sports: Sequence[str] | None = None,
) -> list[dict[str, Any]]:
    """Возвращает неподтверждённых из топ-N вид×пол (SPEC v1.3 §3.5, §5); sports=None — все виды, пустой список — ничего."""
    from sqlalchemy import text

    if sports is not None and not sports:
        return []
    if top_n is None or top_n <= 0:
        top_n = await get_top_n_setting(session)

    params = {"top_n": top_n, "sports": list(sports) if sports is not None else None}
    rows = (await session.execute(text(UNVERIFIED_QUEUE_SQL), params)).mappings().all()
    return [dict(r) for r in rows]


async def confirm_athlete_employee(
    session: Any,
    athlete_id: int,
    user_id: int | None = None,
    comment: str | None = None,
) -> None:
    """Подтверждает статус сотрудника ('confirmed') и фиксирует действие в audit_log (SPEC v1.3 §3.5)."""
    import json

    from sqlalchemy import text

    old_status = (
        await session.execute(
            text("SELECT employee_status FROM athlete WHERE id = :id"),
            {"id": athlete_id},
        )
    ).scalar() or "presumed"

    await session.execute(
        text("UPDATE athlete SET employee_status = 'confirmed', review_reason = NULL WHERE id = :id"),
        {"id": athlete_id},
    )

    diff = {
        "old_status": old_status,
        "new_status": "confirmed",
        "comment": comment,
    }
    await session.execute(
        text("""
            INSERT INTO audit_log (user_id, action, entity, entity_id, diff, created_at)
            VALUES (:user_id, 'verify_employee_status', 'athlete', :entity_id, CAST(:diff AS jsonb), NOW())
        """),
        {"user_id": user_id, "entity_id": athlete_id, "diff": json.dumps(diff)},
    )
    await session.commit()


async def get_rating_page(session: Any, **kwargs: Any) -> dict[str, Any]:
    return await RatingRepository(session).get_rating_page(**kwargs)


async def get_rating_me_row(session: Any, athlete_id: int, gender: str | None = None) -> dict[str, Any] | None:
    return await RatingRepository(session).get_rating_me_row(athlete_id, gender)


async def get_rating_norms(session: Any, year: int = 2026) -> dict[str, Any]:
    return await RatingRepository(session).get_rating_norms(year)


def recalculate_rating_sync(
    conn: Any = None, *, as_of: Any = None, formula_version: str = FORMULA_VERSION,
    commit: bool = True, affected_sports: set[str] | None = None, scores_only: bool = False,
) -> dict[str, Any]:
    """Синхронный пересчёт для CLI/фоновых скриптов через psycopg; affected_sports=None — все виды."""
    import json
    from datetime import date, timedelta

    import psycopg

    from app.config import DATABASE_URL, normalize_postgres_url
    from app.modules.rating.calculator import _calculate_score

    should_close = False
    if conn is None:
        conn = psycopg.connect(normalize_postgres_url(DATABASE_URL))
        should_close = True

    try:
        cur = conn.cursor()
        sport_definitions = [
            ("run", formula_version, ["run"]),
            ("ski", SPORT_FORMULA_VERSIONS["ski"], ["ski", "biathlon"]),
            ("triathlon", SPORT_FORMULA_VERSIONS["triathlon"], ["triathlon"]),
            ("trail", SPORT_FORMULA_VERSIONS["trail"], ["trail"]),
        ]
        scoring_groups = set(RATING_SPORTS) if affected_sports is None else affected_sports
        scoring_sports = [
            sport for group, _, sports in sport_definitions if group in scoring_groups for sport in sports
        ]
        scoring_versions = [version for group, version, _ in sport_definitions if group in scoring_groups]
        end_date = as_of or date.today()
        start_date = end_date - timedelta(days=RATING_PERIOD_DAYS)
        start_str = start_date.isoformat()
        end_str = end_date.isoformat()

        cur.execute("SELECT pg_advisory_xact_lock(hashtextextended('collection:publication', 0))")
        cur.execute(f"""
            DELETE FROM rating_score s USING result r, race ra, competition c
            WHERE s.result_id=r.id AND r.race_id=ra.id AND ra.competition_id=c.id
              AND (
                  ra.superseded_by_race_id IS NOT NULL
                  OR (s.formula_version = ANY(%s) AND (
                      r.collection_review
                      OR (ra.race_type = 'relay'
                          AND {SPORT_SQL} <> 'triathlon')
                      OR s.formula_version <> {formula_version_sql(SPORT_SQL, "%s")}
                  ))
              )
        """, (
            scoring_versions,
            formula_version,
        ))

        cur.execute("SELECT distance_class, gender, value, unit, year FROM rating_norm")
        norms = {
            (row[0], row[1]): {"value": row[2], "unit": row[3], "year": row[4]}
            for row in cur.fetchall()
        }

        official = "(ra.source_discipline = 'ski-biathlon' OR (ra.sport = 'trail' AND ra.place_by = 'official'))"
        cur.execute(f"""
            SELECT r.id, r.race_id, r.status, r.duplicate_of, r.gender,
                   CASE WHEN {official} THEN NULL ELSE r.chip_time_s END,
                   CASE WHEN {official} THEN r.official_time_s
                        WHEN {SPORT_SQL} <> 'run'
                        THEN COALESCE(r.gun_time_s, r.official_time_s) ELSE r.gun_time_s END,
                   COALESCE(r.distance_km, ra.distance_km_raw), r.position, r.position_gender,
                   ra.distance_type, ra.discipline, {SPORT_SQL},
                   CASE WHEN ra.class_source = 'manual' THEN ra.scoring_class
                        ELSE COALESCE(ra.scoring_class, ra.source_distance_class) END,
                   ra.elevation_gain_m, ra.is_rl_series, ra.special, c.date_begin, r.age_group,
                   ra.race_type = 'relay', {official}
            FROM result r
            JOIN race ra ON ra.id = r.race_id
            JOIN competition c ON c.id = ra.competition_id
            WHERE {SPORT_SQL} = ANY(%s)
              AND NOT r.collection_review
              AND (ra.race_type IS DISTINCT FROM 'relay'
                   OR {SPORT_SQL} = 'triathlon')
              AND ra.superseded_by_race_id IS NULL
        """, (scoring_sports,))
        rows = cur.fetchall()

        group_stats = build_group_stats(
            (row[1], row[4], None if row[19] else row[18], row[2], row[3], row[5] if row[5] is not None else row[6])
            for row in rows
        )

        sorted_times = {}
        score_rows = []
        relay_scores: dict[int, tuple[str, float | None, str | None, dict[str, Any]]] = {}
        scored_count = 0
        for row in rows:
            (
                rid, race_id, status, dup, gender, chip_s, gun_s, dist_km,
                pos, pos_gender, dist_type, disc, sport, scoring_class,
                elevation_m, is_rl_series, special, dbegin, age_group, is_relay, use_official,
            ) = row
            sport_val = sport or "run"
            group_label, stats = pick_group_stats(
                group_stats, sport_val, race_id, gender, age_group, relay=bool(is_relay),
            )
            dist_class = (
                scoring_class if sport_val == "triathlon"
                else scoring_class or dist_type or (f"{int(dist_km)}km" if dist_km else None)
            )
            norm = norms.get((dist_class, gender))
            place = pos_gender or pos
            if use_official and sport_val == "ski" and pos_gender is None:
                key = (race_id, gender)
                if key not in sorted_times:
                    sorted_times[key] = sorted(stats.get("times", []))
                place = 1 + bisect_left(sorted_times[key], gun_s) if gun_s is not None else None
            finishers_count = group_stats.get((race_id, gender, None), {}).get("count")
            leader_time_s = stats.get("leader_time_s")
            median_time_s = stats.get("median_time_s")

            points, reason, breakdown = _calculate_score(
                status=status,
                duplicate_of=dup,
                gender=gender,
                distance_class=dist_class,
                event_date=str(dbegin) if dbegin else None,
                chip_time_s=chip_s,
                gun_time_s=gun_s,
                distance_km=dist_km,
                norm_value=norm["value"] if norm else None,
                norm_unit=norm["unit"] if norm else None,
                norm_year=norm["year"] if norm else None,
                sport=sport_val,
                finishers_count=finishers_count,
                place=place,
                leader_time_s=leader_time_s,
                median_time_s=median_time_s,
                elevation_gain_m=elevation_m,
                special=special or "regular",
                is_rl_series=bool(is_rl_series),
                discipline=disc,
                group=group_label,
                group_size=stats.get("group_size"),
                relay=bool(is_relay),
                formula_version=formula_version if sport_val == "run" else None,
            )
            if use_official and breakdown.get("time_kind"):
                breakdown["time_kind"] = "official"
            f_ver = breakdown.get("formula_version") or formula_version
            breakdown_json = json.dumps(breakdown, ensure_ascii=False, allow_nan=False)
            score_rows.append((rid, f_ver, points, reason, breakdown_json))
            if is_relay:
                relay_scores[rid] = (f_ver, points, reason, breakdown)
            if points is not None:
                scored_count += 1

        cur.executemany("""
            INSERT INTO rating_score (result_id, formula_version, points, reason, breakdown_json)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (result_id, formula_version) DO UPDATE SET
                points = EXCLUDED.points,
                reason = EXCLUDED.reason,
                breakdown_json = EXCLUDED.breakdown_json
        """, score_rows)

        if "triathlon" in scoring_groups:
            replace_member_scores(cur, relay_scores)

        rl_map = {}
        cur.execute("SELECT to_regclass('rl_points') IS NOT NULL")
        if (cur.fetchone() or (False,))[0]:
            cur.execute("""
                SELECT DISTINCT ON (athlete_id) athlete_id, points FROM rl_points
                WHERE season = %s ORDER BY athlete_id, computed_at DESC
            """, (ski_season_label(end_date),))
            rl_map = {row[0]: float(row[1]) for row in cur.fetchall()}
        else:
            logger.warning("Таблица rl_points отсутствует, очки RL не учитываются")

        rated: dict[str, dict[str, Any]] = {}
        for sp, f_ver, sports in sport_definitions:
            if scores_only or sp not in scoring_groups:
                continue
            cur.execute(f"""
                SELECT a.id AS athlete_id, SUM(s.points) AS points,
                       MAX(s.points) AS best_points, COUNT(*) AS starts_count
                FROM athlete a
                JOIN (
                    {member_scores_union_sql(with_formula_version=True)}
                ) s ON s.athlete_id = a.id
                JOIN result r ON r.id = s.result_id
                JOIN race ra ON ra.id = r.race_id
                JOIN competition c ON c.id = ra.competition_id
                WHERE s.points IS NOT NULL
                  AND c.date_begin BETWEEN %s AND %s
                  AND {SPORT_SQL} = ANY(%s)
                  AND ra.superseded_by_race_id IS NULL
                  AND s.formula_version = %s
                GROUP BY a.id
                ORDER BY points DESC, best_points DESC, starts_count DESC, a.id ASC
            """, (start_date, end_date, sports, f_ver))
            sp_rows = cur.fetchall()

            processed = []
            for row in sp_rows:
                aid = row[0]
                pts = float(row[1])
                b_pts = float(row[2])
                starts = int(row[3])
                if sp == "ski" and aid in rl_map:
                    pts += rl_map[aid] / 7.0
                processed.append((aid, pts, b_pts, starts))

            processed.sort(key=lambda x: (x[1], x[2], x[3], -x[0]), reverse=True)
            rated[sp] = {"formula_version": f_ver, "athletes_rated": len(processed)}

            cur.execute("""
                DELETE FROM rating_entry
                WHERE sport = %s AND period_type = 'rolling'
                  AND period_start = %s AND period_end = %s
            """, (sp, start_str, end_str))
            entry_rows = [
                (sp, "rolling", start_str, end_str, item[0], f_ver, item[1], item[2], item[3], rank)
                for rank, item in enumerate(processed, 1)
            ]
            cur.executemany("""
                INSERT INTO rating_entry (
                    sport, period_type, period_start, period_end,
                    athlete_id, formula_version, points, best_points, starts_count, rank
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (sport, period_type, period_start, period_end, athlete_id) DO UPDATE SET
                    points = EXCLUDED.points,
                    best_points = EXCLUDED.best_points,
                    starts_count = EXCLUDED.starts_count,
                    rank = EXCLUDED.rank
            """, entry_rows)

            cur.execute("""
                DELETE FROM rating_snapshot
                WHERE sport = %s AND taken_on = %s
            """, (sp, end_date))
            snap_rows = [
                (sp, end_date, item[0], rank, item[1])
                for rank, item in enumerate(processed, 1)
            ]
            cur.executemany("""
                INSERT INTO rating_snapshot (sport, taken_on, athlete_id, rank, points)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (sport, taken_on, athlete_id) DO UPDATE SET
                    rank = EXCLUDED.rank,
                    points = EXCLUDED.points
            """, snap_rows)

        if commit:
            conn.commit()
        return {
            "formula_version": formula_version,
            "period_start": start_str,
            "period_end": end_str,
            "results_scored": scored_count,
            "athletes_rated": rated.get("run", {}).get("athletes_rated", 0),
            "sports": rated,
        }
    finally:
        if should_close:
            conn.close()
