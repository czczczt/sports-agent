"""Черновики и подтверждение ручного импорта протокола через общий конвейер."""
from __future__ import annotations

import logging
import uuid
from datetime import date, timedelta
from typing import Any

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from app.config import DATABASE_URL, normalize_postgres_url
from app.core.names import norm_name
from app.modules.manual_import.parsing import PID_PREFIX, build_event
from app.modules.rating.calculator import RATING_PERIOD_DAYS
from app.modules.runs.repository import complete
from app.pipeline.collection_repository import save_race_rows
from app.pipeline.duplicates import reconcile_duplicates
from app.pipeline.errors import PilotRejected
from app.pipeline.rating_publication import publish_rating
from app.pipeline.validation import validate_event
from app.services.privacy_service import _ANONYMIZE_SET
from app.services.rating_service import recalculate_rating_sync
from parser_running.normalize import is_sber_club

logger = logging.getLogger(__name__)
DRAFT_TTL = timedelta(hours=24)
LOCK_SQL = "SELECT pg_advisory_xact_lock(hashtextextended('collection:publication', 0))"


class DraftNotFound(Exception):
    pass


class DraftExpired(Exception):
    pass


class ImportConflict(Exception):
    pass


class ImportRejected(Exception):
    pass


def _connect() -> psycopg.Connection:
    return psycopg.connect(normalize_postgres_url(DATABASE_URL))


def race_context(conn: psycopg.Connection, race_id: int) -> dict[str, Any] | None:
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(
            """SELECT r.id, r.competition_id, r.external_id, r.name, r.distance_km_raw, r.race_type, r.place_by,
                      r.timing_type, r.discipline, r.source_url, r.elevation_gain_m, r.season, r.series,
                      r.source_discipline, r.source_distance_class,
                      COALESCE(r.sport, c.sport_type, 'run') AS sport, c.source_id,
                      c.external_id AS comp_external_id, c.name AS comp_name, c.date_begin::text AS date_begin
               FROM race r JOIN competition c ON c.id = r.competition_id WHERE r.id = %s""",
            (race_id,),
        ).fetchone()


def check_event(ctx: dict[str, Any], rows: list[dict]) -> str | None:
    """Прогоняет validate_event без записи; возвращает причину отказа или None."""
    event = build_event(ctx, rows)
    try:
        if not ctx["date_begin"]:
            raise PilotRejected("У старта не указана дата")
        validate_event(event)
    except (PilotRejected, ValueError, KeyError) as exc:
        return str(exc)
    return None


def race_row_counts(conn: psycopg.Connection, race_id: int) -> dict[str, int]:
    manual, foreign = conn.execute(
        """SELECT count(*) FILTER (WHERE external_participant_id LIKE %s),
                  count(*) FILTER (WHERE external_participant_id IS NULL OR external_participant_id NOT LIKE %s)
           FROM result WHERE race_id = %s""",
        (PID_PREFIX + "%", PID_PREFIX + "%", race_id),
    ).fetchone()
    return {"manual_rows": manual, "foreign_rows": foreign}


def link_stats(conn: psycopg.Connection, rows: list[dict]) -> dict[str, int]:
    keys = sorted({norm_name(row["full_name_raw"]) for row in rows})
    known = {
        (key, gender, year): count for key, gender, year, count in conn.execute(
            """SELECT name_key, gender, birth_year, count(*) FROM athlete
               WHERE name_key = ANY(%s) GROUP BY name_key, gender, birth_year""",
            (keys,),
        ).fetchall()
    }
    stats = {"linked": 0, "ambiguous": 0, "new_athletes": 0, "unlinked": 0}
    for row in rows:
        if row["gender"] not in {"M", "F"} or not row["birth_year"]:
            stats["unlinked"] += 1
            continue
        found = known.get((norm_name(row["full_name_raw"]), row["gender"], row["birth_year"]), 0)
        if found > 1:
            stats["ambiguous"] += 1
        elif found:
            stats["linked"] += 1
        elif is_sber_club(row["club_raw"]):
            stats["new_athletes"] += 1
        else:
            stats["unlinked"] += 1
    return stats


def store_preview(race_id: int, user_id: int | None, rows: list[dict]) -> dict[str, Any]:
    """Проверяет строки на текущем состоянии БД и, если подтверждение возможно, сохраняет черновик."""
    with _connect() as conn:
        ctx = race_context(conn, race_id)
        if ctx is None:
            raise DraftNotFound
        counts = race_row_counts(conn, race_id)
        stats = link_stats(conn, rows)
        failure = check_event(ctx, rows) if rows else "Нет строк для импорта"
        if failure is None and counts["foreign_rows"]:
            failure = "В дистанции есть результаты из других источников"
        token = expires = None
        if failure is None:
            token = uuid.uuid4()
            payload = [{k: v for k, v in row.items() if k != "_line"} for row in rows]
            expires = conn.execute(
                """INSERT INTO manual_import_draft(token, race_id, user_id, payload, expires_at)
                   VALUES (%s, %s, %s, %s, now() + %s) RETURNING expires_at""",
                (token, race_id, user_id, Jsonb(payload), DRAFT_TTL),
            ).fetchone()[0]
        return {
            "validation_ok": failure is None, "validation_error": failure, "linking": stats, "existing": counts,
            "draft_token": str(token) if token else None, "expires_at": expires,
        }


def _publish(conn: psycopg.Connection, ctx: dict[str, Any], race_id: int) -> tuple[bool, int | None]:
    sport = "ski" if ctx["sport"] == "biathlon" else ctx["sport"]
    today = date.today()
    event_date = date.fromisoformat(ctx["date_begin"][:10])
    if not today - timedelta(days=RATING_PERIOD_DAYS) <= event_date <= today:
        return False, None
    if sport != "run":
        recalculate_rating_sync(conn, as_of=today, commit=False, affected_sports={sport})
        return True, None
    run_id = conn.execute(
        "INSERT INTO pilot_run(source_id,event_code,status,phase) VALUES (%s,%s,'succeeded','done') RETURNING id",
        (ctx["source_id"], f"manual:{race_id}"),
    ).fetchone()[0]
    version_id = publish_rating(conn, run_id, as_of=today, affected_sports={sport}, require_running=False)
    complete(conn, run_id, 1, version_id)
    return True, version_id


def confirm(race_id: int, token: str, user_id: int | None) -> dict[str, Any]:
    try:
        token_value = uuid.UUID(token)
    except ValueError:
        raise DraftNotFound from None
    with _connect() as conn:
        conn.execute(LOCK_SQL)
        draft = conn.execute(
            """SELECT race_id, status, payload, result, expires_at < now()
               FROM manual_import_draft WHERE token = %s FOR UPDATE""",
            (token_value,),
        ).fetchone()
        if draft is None or draft[0] != race_id:
            raise DraftNotFound
        _, status, payload, result, expired = draft
        if status == "confirmed":
            return {**result, "replayed": True}
        if expired or payload is None:
            raise DraftExpired
        ctx = race_context(conn, race_id)
        if ctx is None:
            raise DraftNotFound
        failure = check_event(ctx, payload)
        if failure:
            raise ImportRejected(failure)
        if race_row_counts(conn, race_id)["foreign_rows"]:
            raise ImportConflict("В дистанции есть результаты из других источников. Удали протокол и повтори импорт.")
        incoming = [row["external_participant_id"] for row in payload]
        anonymized_ids = [
            row[0]
            for row in conn.execute(
                """SELECT external_participant_id FROM result
                   WHERE race_id = %s AND external_participant_id LIKE %s AND is_anonymized IS TRUE""",
                (race_id, PID_PREFIX + "%"),
            ).fetchall()
        ]
        removed = conn.execute(
            """DELETE FROM result WHERE race_id = %s AND external_participant_id LIKE %s
               AND NOT (external_participant_id = ANY(%s))""",
            (race_id, PID_PREFIX + "%", incoming),
        ).rowcount
        event = build_event(ctx, payload)
        comp = event["competition"]
        try:
            save_race_rows(conn, ctx["source_id"], ctx["competition_id"], comp, event["races"][0]["race"], payload)
            reconcile_duplicates(conn, ctx["competition_id"])
            if anonymized_ids:
                conn.execute(
                    f"UPDATE result SET {_ANONYMIZE_SET} WHERE race_id = %s AND external_participant_id = ANY(%s)",
                    (race_id, anonymized_ids),
                )
            recalculated, version_id = _publish(conn, ctx, race_id)
        except PilotRejected as exc:
            raise ImportRejected(str(exc)) from exc
        linked = conn.execute(
            """SELECT count(*) FROM result r JOIN result_athlete l ON l.result_id = r.id
               WHERE r.race_id = %s AND r.external_participant_id LIKE %s""",
            (race_id, PID_PREFIX + "%"),
        ).fetchone()[0]
        result = {
            "race_id": race_id, "imported_rows": len(payload), "removed_rows": removed, "total_count": len(payload),
            "linked_rows": linked, "rating_recalculated": recalculated, "rating_version_id": version_id,
        }
        conn.execute(
            """INSERT INTO audit_log(user_id, action, entity, entity_id, diff, created_at)
               VALUES (%s, 'manual_import_confirm', 'race', %s, %s, now())""",
            (user_id, race_id, Jsonb({**result, "draft_token": token})),
        )
        conn.execute(
            "UPDATE manual_import_draft SET status='confirmed', payload=NULL, result=%s WHERE token=%s",
            (Jsonb(result), token_value),
        )
        return {**result, "replayed": False}
