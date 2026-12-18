"""Apply reviewed trail metadata and publish its rating atomically."""

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb

from app.modules.runs.repository import complete
from app.pipeline.operator_issues import check_elevation
from app.pipeline.rating_publication import publish_rating


class TrailConflict(Exception):
    """The race changed since the permission check."""


def correct_trail(dsn, race_id, revision, updates, user_id, diff):
    with psycopg.connect(dsn) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(hashtextextended('collection:publication', 0))")
        updates = {**updates, "elevation_reviewed": updates["elevation_gain_m"] is not None}
        assignments = sql.SQL(", ").join(
            sql.SQL("{} = %s").format(sql.Identifier(key)) for key in updates
        )
        row = conn.execute(
            sql.SQL("""UPDATE race r SET {} FROM competition c
                       WHERE r.id=%s AND r.xmin::text=%s AND c.id=r.competition_id
                       RETURNING c.source_id, c.id, r.external_id""").format(assignments),
            (*updates.values(), race_id, revision),
        ).fetchone()
        if not row:
            raise TrailConflict("Дистанция изменилась. Обновите страницу.")
        source_id, competition_id, external_id = row
        check_elevation(conn, source_id, competition_id,
                        {"sport": "trail", "external_id": external_id}, updates["elevation_gain_m"])
        run_id = conn.execute(
            """INSERT INTO pilot_run(source_id,event_code,status,phase)
               VALUES (%s,%s,'succeeded','done') RETURNING id""",
            (source_id, f"trail:{race_id}"),
        ).fetchone()[0]
        version_id = publish_rating(conn, run_id, affected_sports={"trail"}, require_running=False)
        complete(conn, run_id, 1, version_id)
        conn.execute(
            """INSERT INTO audit_log(user_id,action,entity,entity_id,diff,created_at)
               VALUES (%s,'update_race','race',%s,%s,now())""",
            (user_id, race_id, Jsonb({**diff, "rating_version_id": version_id})),
        )


async def correction_status(repo, race_id, job_id, user_id):
    return await repo.scalar(
        """SELECT status FROM procrastinate_jobs WHERE id=:job_id
           AND task_name='app.worker.correct_trail_task'
           AND args->>'race_id'=:race_id AND args->>'user_id'=:user_id""",
        {"job_id": job_id, "race_id": str(race_id), "user_id": str(user_id)},
    )
