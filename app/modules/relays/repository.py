import json
from typing import Any

from psycopg.types.json import Jsonb

from app.modules.rating.calculator import SPORT_FORMULA_VERSIONS

VISIBLE_MEMBER_SQL = (
    "ma.is_hidden IS NOT TRUE AND (ma.employee_status IS NULL OR ma.employee_status != 'not_employee')"
)
ATHLETE_IS_MEMBER_SQL = "EXISTS (SELECT 1 FROM relay_member rm WHERE rm.result_id=r.id AND rm.athlete_id=:athlete_id)"
ANONYMIZE_MEMBER_SET = "full_name_raw = 'Участник', club_raw = NULL, is_anonymized = true"
RESULT_HAS_EMPLOYEE_MEMBER_SQL = """EXISTS (
    SELECT 1 FROM relay_member m
    JOIN athlete a ON a.id = m.athlete_id
    WHERE m.result_id = r.id AND a.employee_status != 'not_employee'
)"""
MEMBER_VISIBLE_SQL = (
    "a.id IS NOT NULL AND a.is_hidden IS NOT TRUE "
    "AND (a.employee_status IS NULL OR a.employee_status != 'not_employee')"
)


def team_has_visible_member_sql(extra: str = "") -> str:
    return (
        "EXISTS (SELECT 1 FROM relay_member rm JOIN athlete ma ON ma.id=rm.athlete_id "
        f"WHERE rm.result_id=r.id AND {VISIBLE_MEMBER_SQL}{extra})"
    )


TEAM_HAS_VISIBLE_MEMBER_SQL = team_has_visible_member_sql()


def member_scores_union_sql(with_formula_version: bool = False) -> str:
    extra_score = ", s.formula_version" if with_formula_version else ""
    extra_member = ", ms.formula_version" if with_formula_version else ""
    return f"""
                    SELECT link.athlete_id, s.result_id, s.points{extra_score}
                    FROM result_athlete link
                    JOIN rating_score s ON s.result_id = link.result_id
                    JOIN result lr ON lr.id = link.result_id
                    JOIN race lra ON lra.id = lr.race_id AND lra.race_type IS DISTINCT FROM 'relay'
                    UNION ALL
                    SELECT m.athlete_id, m.result_id, ms.points{extra_member}
                    FROM relay_member m JOIN relay_member_score ms ON ms.member_id = m.id
                    WHERE m.athlete_id IS NOT NULL
    """


def anonymize_non_employee_members_sql() -> str:
    return f"""
            UPDATE relay_member m
            SET {ANONYMIZE_MEMBER_SET}
            WHERE m.is_anonymized IS NOT TRUE
              AND NOT EXISTS (
                    SELECT 1 FROM athlete a
                    WHERE a.id = m.athlete_id AND a.employee_status != 'not_employee'
              )
            """


def anonymize_athlete_members_sql() -> str:
    return f"""
            UPDATE relay_member SET {ANONYMIZE_MEMBER_SET}
            WHERE athlete_id = :athlete_id AND is_anonymized IS NOT TRUE
            """


def anonymize_new_members_sql() -> str:
    return f"""
            UPDATE relay_member m
            SET {ANONYMIZE_MEMBER_SET}
            FROM result r
            WHERE r.id = m.result_id AND m.athlete_id = :athlete_id AND m.is_anonymized IS NOT TRUE
              AND r.created_at >= :window_start AND r.created_at > :since
            """


async def members_of_race(repo: Any, race_id: int):
    return await repo.rows(
        """
        SELECT m.result_id, m.legs, m.gender, m.splits,
               CASE WHEN a.id IS NOT NULL AND a.is_hidden IS NOT TRUE
                         AND (a.employee_status IS NULL OR a.employee_status != 'not_employee')
                    THEN m.birth_year END AS birth_year,
               CASE WHEN a.id IS NOT NULL AND a.is_hidden IS NOT TRUE
                         AND (a.employee_status IS NULL OR a.employee_status != 'not_employee')
                    THEN m.athlete_id END AS athlete_id,
               CASE WHEN a.id IS NOT NULL AND a.is_hidden IS NOT TRUE
                         AND (a.employee_status IS NULL OR a.employee_status != 'not_employee')
                    THEN m.full_name_raw ELSE 'Участник' END AS full_name_raw
        FROM relay_member m
        JOIN web_result r ON r.id=m.result_id
        LEFT JOIN athlete a ON a.id=m.athlete_id
        WHERE r.race_id=:id AND r.duplicate_of IS NULL
        ORDER BY m.result_id, m.id
    """,
        {"id": race_id},
    )


async def athlete_relay_results(repo: Any, athlete_id: int):
    return await repo.rows(
        f"""
            SELECT
                r.id AS result_id,
                e.id AS event_id,
                e.title AS event_title,
                e.date_begin AS event_date,
                e.sport AS sport,
                s.name AS source_name,
                ra.id AS race_id,
                ra.name_raw AS distance_name,
                ra.norm_distance,
                ra.distance_m,
                ra.total_count AS race_total_count,
                r.place_abs,
                NULL::integer AS place_gender,
                r.chip_time_s,
                r.gun_time_s,
                ms.points AS rating_points,
                ms.reason AS rating_reason,
                ms.breakdown_json AS rating_breakdown_json,
                r.status,
                NULL::text AS bib,
                NULL::integer AS max_fin_place,
                NULL::integer AS race_participants_count,
                m.splits,
                r.full_name_raw AS team_name
            FROM relay_member m
            JOIN relay_member_score ms ON ms.member_id = m.id AND ms.formula_version = '{SPORT_FORMULA_VERSIONS["triathlon"]}'
            JOIN web_result r ON r.id = m.result_id
            JOIN web_race ra ON ra.id = r.race_id
            JOIN web_event e ON e.id = ra.event_id
            JOIN source s ON s.id = e.source_id
            WHERE m.athlete_id = :athlete_id
              AND r.status = 'FIN'
              AND r.duplicate_of IS NULL
            ORDER BY e.date_begin DESC, r.id DESC
        """,
        {"athlete_id": athlete_id},
    )


def save_members(con, result_id, members, anonymized, find_athlete) -> None:
    pids = [str(member["external_participant_id"]) for member in members]
    con.execute(
        "DELETE FROM relay_member WHERE result_id=%s AND NOT (external_participant_id = ANY(%s))",
        (result_id, pids),
    )
    for member in members:
        member_id, athlete_id, redacted = con.execute(
            """INSERT INTO relay_member(result_id, external_participant_id, legs, full_name_raw, gender,
                                        birth_year, club_raw, splits, is_anonymized)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
               ON CONFLICT (result_id, external_participant_id) DO UPDATE SET legs=excluded.legs,
                 gender=CASE WHEN relay_member.is_anonymized THEN relay_member.gender ELSE excluded.gender END,
                 splits=excluded.splits,
                 full_name_raw=CASE WHEN relay_member.is_anonymized THEN relay_member.full_name_raw
                                    ELSE excluded.full_name_raw END,
                 birth_year=CASE WHEN relay_member.is_anonymized THEN relay_member.birth_year
                                 ELSE excluded.birth_year END,
                 club_raw=CASE WHEN relay_member.is_anonymized THEN NULL ELSE excluded.club_raw END
               RETURNING id, athlete_id, is_anonymized""",
            (
                result_id,
                str(member["external_participant_id"]),
                member["legs"],
                "Участник" if anonymized else member["full_name_raw"],
                member.get("gender"),
                member.get("birth_year"),
                None if anonymized else member.get("club_raw"),
                Jsonb(member["splits"]) if member.get("splits") is not None else None,
                anonymized,
            ),
        ).fetchone()
        if athlete_id is None and not redacted:
            found = find_athlete(member)
            if found is not None:
                con.execute(
                    "UPDATE relay_member SET athlete_id=%s, link_status='auto' WHERE id=%s",
                    (found, member_id),
                )


def replace_member_scores(cur, result_scores: dict) -> None:
    triathlon_version = SPORT_FORMULA_VERSIONS["triathlon"]
    cur.execute("DELETE FROM relay_member_score WHERE formula_version = %s", (triathlon_version,))
    cur.execute(
        "SELECT id, result_id, legs FROM relay_member WHERE result_id = ANY(%s) AND athlete_id IS NOT NULL",
        (list(result_scores),),
    )
    member_rows = []
    for member_id, result_id, legs in cur.fetchall():
        team_ver, team_points, team_reason, team_breakdown = result_scores[result_id]
        share = None if team_points is None else team_points * legs / 3
        member_breakdown = {
            **team_breakdown,
            "team_points": team_points,
            "legs": legs,
            "team_type": team_breakdown.get("group"),
            "points": share,
        }
        member_rows.append(
            (
                member_id,
                team_ver,
                share,
                team_reason,
                json.dumps(member_breakdown, ensure_ascii=False, allow_nan=False),
            )
        )
    cur.executemany(
        "INSERT INTO relay_member_score (member_id, formula_version, points, reason, breakdown_json) "
        "VALUES (%s, %s, %s, %s, %s)",
        member_rows,
    )
