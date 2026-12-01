import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import NOT_EMPLOYEE_ANONYMIZE_GRACE_DAYS, RAW_TTL_DAYS
from app.core.setting_specs import SETTING_SPECS
from app.modules.auth.session_policy import CLEANUP_RETENTION
from app.modules.relays.repository import (
    RESULT_HAS_EMPLOYEE_MEMBER_SQL,
    anonymize_athlete_members_sql,
    anonymize_new_members_sql,
    anonymize_non_employee_members_sql,
)

logger = logging.getLogger(__name__)

OVERDUE_BATCH_SIZE = 200


def not_employee_since_set(status_param: str) -> str:
    """SET-фрагмент: ставит not_employee_since при входе в not_employee и обнуляет при любом другом статусе."""
    return (
        f"not_employee_since = CASE WHEN CAST(:{status_param} AS varchar) = 'not_employee' "
        "THEN COALESCE(not_employee_since, now()) ELSE NULL END"
    )


NOT_EMPLOYEE_CLOCK = "COALESCE(not_employee_since, created_at)"

DROP_ANONYMIZED_PROPOSALS_SQL = """
DELETE FROM link_proposal p USING result r WHERE r.id = p.result_id AND r.is_anonymized
"""

_ANONYMIZE_SET = """
    full_name_raw = 'Участник', bib = NULL, club_raw = NULL, club_id = NULL, club_source = NULL,
    city = NULL, region = NULL, country = NULL, birth_date = NULL, source_profile_id = NULL,
    is_anonymized = true
"""



async def anonymize_non_employee_results(session: AsyncSession) -> int:
    """Обезличивает строки протоколов, не привязанные ни к одному сотруднику."""
    query = text(
        f"""
        UPDATE result r
        SET {_ANONYMIZE_SET}
        WHERE r.is_anonymized IS NOT TRUE
          AND NOT EXISTS (
                SELECT 1 FROM result_athlete ra
                JOIN athlete a ON a.id = ra.athlete_id
                WHERE ra.result_id = r.id AND a.employee_status != 'not_employee'
          )
          AND NOT {RESULT_HAS_EMPLOYEE_MEMBER_SQL}
        """
    )
    res = await session.execute(query)
    await session.execute(text(anonymize_non_employee_members_sql()))
    await session.execute(text(DROP_ANONYMIZED_PROPOSALS_SQL))
    return res.rowcount or 0


async def anonymize_athlete_results(session: AsyncSession, athlete_id: int, actor_id: int | None) -> int:
    """Обезличивает строки протоколов спортсмена (вердикт not_employee), идемпотентно, с записью в audit_log."""
    res = await session.execute(
        text(
            f"""
            UPDATE result r
            SET {_ANONYMIZE_SET}
            FROM result_athlete ra
            WHERE ra.result_id = r.id AND ra.athlete_id = :athlete_id AND r.is_anonymized IS NOT TRUE
            """
        ),
        {"athlete_id": athlete_id},
    )
    rows = res.rowcount or 0
    await session.execute(text(DROP_ANONYMIZED_PROPOSALS_SQL))
    members = await session.execute(text(anonymize_athlete_members_sql()), {"athlete_id": athlete_id})
    member_rows = members.rowcount or 0
    if rows or member_rows:
        await session.execute(
            text(
                """
                INSERT INTO audit_log (user_id, action, entity, entity_id, diff, created_at)
                VALUES (:user_id, 'anonymize_athlete_results', 'athlete', :athlete_id,
                        CAST(:diff AS jsonb), NOW())
                """
            ),
            {
                "user_id": actor_id,
                "athlete_id": athlete_id,
                "diff": json.dumps({"rows": rows, "relay_members": member_rows}),
            },
        )
    return rows


async def purge_expired_raw_records(
    session: AsyncSession,
    days: int = RAW_TTL_DAYS,
    cutoff_time: datetime | None = None,
) -> int:
    if cutoff_time is None:
        cutoff_time = datetime.now(UTC) - timedelta(days=days)

    select_query = text(
        """
        SELECT id, storage_path
        FROM raw
        WHERE fetched_at < :cutoff AND purged_at IS NULL
        """
    )
    rows = (await session.execute(select_query, {"cutoff": cutoff_time})).fetchall()
    if not rows:
        return 0

    for row in rows:
        storage_path = row[1]
        if storage_path:
            try:
                p = Path(storage_path)
                if p.is_file():
                    p.unlink()
            except OSError:
                pass

    update_query = text(
        """
        UPDATE raw
        SET purged_at = now()
        WHERE fetched_at < :cutoff AND purged_at IS NULL
        """
    )
    res = await session.execute(update_query, {"cutoff": cutoff_time})
    return res.rowcount or 0


async def purge_stale_auth_sessions(session: AsyncSession, now: datetime | None = None) -> int:
    cutoff = (now or datetime.now(UTC)) - CLEANUP_RETENTION
    res = await session.execute(
        text("""
            DELETE FROM auth_session
            WHERE absolute_expires_at < :cutoff OR revoked_at < :cutoff
        """),
        {"cutoff": cutoff},
    )
    return res.rowcount or 0


async def purge_expired_bulk_drafts(session: AsyncSession, days: int = RAW_TTL_DAYS) -> int:
    cutoff = datetime.now(UTC) - timedelta(days=days)
    res = await session.execute(
        text("""
            UPDATE bulk_draft d
            SET payload = NULL,
                status = CASE WHEN d.status = 'ready' THEN 'failed' ELSE d.status END,
                error = CASE WHEN d.status = 'ready' THEN :expired ELSE d.error END
            FROM bulk_batch b
            WHERE b.id = d.batch_id AND b.created_at < :cutoff AND d.payload IS NOT NULL
        """),
        {"cutoff": cutoff, "expired": "Срок хранения черновика истёк. Запусти сбор повторно."},
    )
    return res.rowcount or 0


async def purge_expired_manual_import_drafts(session: AsyncSession) -> int:
    res = await session.execute(text("DELETE FROM manual_import_draft WHERE expires_at < now()"))
    return res.rowcount or 0


def not_employee_transition_action(old_status: str | None, new_status: str | None) -> str | None:
    """Имя audit-действия при входе в not_employee или откате из него; None, если граница статуса не пересечена."""
    if new_status == "not_employee" and old_status != "not_employee":
        return "not_employee_marked"
    if old_status == "not_employee" and new_status and new_status != "not_employee":
        return "not_employee_cancelled"
    return None


async def _overdue_not_employee_ids(session: AsyncSession, cutoff: datetime, after_id: int, limit: int) -> list[int]:
    res = await session.execute(
        text(
            f"""
            SELECT id FROM athlete
            WHERE employee_status = 'not_employee' AND {NOT_EMPLOYEE_CLOCK} <= :cutoff AND id > :after_id
            ORDER BY id
            LIMIT :limit
            """
        ),
        {"cutoff": cutoff, "after_id": after_id, "limit": limit},
    )
    return list(res.scalars().all())


async def _anonymize_if_still_overdue(session: AsyncSession, athlete_id: int, cutoff: datetime) -> int:
    locked = await session.execute(
        text(
            f"""
            SELECT id FROM athlete
            WHERE id = :athlete_id AND employee_status = 'not_employee' AND {NOT_EMPLOYEE_CLOCK} <= :cutoff
            FOR UPDATE
            """
        ),
        {"athlete_id": athlete_id, "cutoff": cutoff},
    )
    if locked.scalar_one_or_none() is None:
        return 0
    return await anonymize_athlete_results(session, athlete_id, None)


async def anonymize_overdue_not_employees(
    session_factory: Callable[[], Any],
    grace_days: int = NOT_EMPLOYEE_ANONYMIZE_GRACE_DAYS,
    now: datetime | None = None,
    batch_size: int = OVERDUE_BATCH_SIZE,
) -> dict[str, int]:
    """Необратимо обезличивает результаты всех not_employee с истёкшим grace; сбой одного не останавливает остальных."""
    cutoff = (now or datetime.now(UTC)) - timedelta(days=grace_days)
    stats = {"athletes": 0, "rows": 0, "failed": 0}
    after_id = 0
    while True:
        async with session_factory() as session:
            ids = await _overdue_not_employee_ids(session, cutoff, after_id, batch_size)
        if not ids:
            return stats
        for athlete_id in ids:
            try:
                async with session_factory() as session:
                    async with session.begin():
                        rows = await _anonymize_if_still_overdue(session, athlete_id, cutoff)
            except Exception:
                logger.exception("Not-employee anonymization failed for athlete %s", athlete_id)
                stats["failed"] += 1
                continue
            stats["athletes"] += 1
            stats["rows"] += rows
        after_id = ids[-1]


def _window_days_from_setting(value: Any) -> int:
    default = SETTING_SPECS["match_window_days"].default
    if isinstance(value, dict):
        value = value.get("value")
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return default
    return value


async def get_match_window_days(session: AsyncSession) -> int:
    """Читает настройку match_window_days; при отсутствии или мусоре возвращает значение по умолчанию."""
    value = (await session.execute(text("SELECT value FROM setting WHERE key = 'match_window_days'"))).scalar()
    return _window_days_from_setting(value)


async def _not_employee_ids_with_clock(session: AsyncSession, after_id: int, limit: int) -> list[int]:
    res = await session.execute(
        text(
            """
            SELECT id FROM athlete
            WHERE employee_status = 'not_employee' AND not_employee_since IS NOT NULL AND id > :after_id
            ORDER BY id
            LIMIT :limit
            """
        ),
        {"after_id": after_id, "limit": limit},
    )
    return list(res.scalars().all())


async def _anonymize_new_rows(session: AsyncSession, athlete_id: int, window_start: datetime) -> int:
    locked = await session.execute(
        text(
            """
            SELECT not_employee_since FROM athlete
            WHERE id = :athlete_id AND employee_status = 'not_employee' AND not_employee_since IS NOT NULL
            FOR UPDATE
            """
        ),
        {"athlete_id": athlete_id},
    )
    since = locked.scalar_one_or_none()
    if since is None:
        return 0
    res = await session.execute(
        text(
            f"""
            UPDATE result r
            SET {_ANONYMIZE_SET}
            FROM result_athlete ra
            WHERE ra.result_id = r.id AND ra.athlete_id = :athlete_id AND r.is_anonymized IS NOT TRUE
              AND r.created_at >= :window_start AND r.created_at > :since
            """
        ),
        {"athlete_id": athlete_id, "window_start": window_start, "since": since},
    )
    await session.execute(text(DROP_ANONYMIZED_PROPOSALS_SQL))
    members = await session.execute(
        text(anonymize_new_members_sql()),
        {"athlete_id": athlete_id, "window_start": window_start, "since": since},
    )
    member_rows = members.rowcount or 0
    rows = res.rowcount or 0
    if rows or member_rows:
        await session.execute(
            text(
                """
                INSERT INTO audit_log (user_id, action, entity, entity_id, diff, created_at)
                VALUES (NULL, 'anonymize_new_results', 'athlete', :athlete_id, CAST(:diff AS jsonb), NOW())
                """
            ),
            {"athlete_id": athlete_id, "diff": json.dumps({"rows": rows, "relay_members": member_rows})},
        )
    return rows


async def anonymize_new_rows_of_not_employees(
    session_factory: Callable[[], Any],
    now: datetime | None = None,
    batch_size: int = OVERDUE_BATCH_SIZE,
) -> dict[str, int]:
    """Сразу обезличивает строки, появившиеся в окне match_window_days после вердикта not_employee; сбой одного не останавливает остальных."""
    stats = {"athletes": 0, "rows": 0, "failed": 0}
    async with session_factory() as session:
        window_days = await get_match_window_days(session)
    window_start = (now or datetime.now(UTC)) - timedelta(days=window_days)
    after_id = 0
    while True:
        async with session_factory() as session:
            ids = await _not_employee_ids_with_clock(session, after_id, batch_size)
        if not ids:
            return stats
        for athlete_id in ids:
            try:
                async with session_factory() as session:
                    async with session.begin():
                        rows = await _anonymize_new_rows(session, athlete_id, window_start)
            except Exception:
                logger.exception("New-rows anonymization failed for athlete %s", athlete_id)
                stats["failed"] += 1
                continue
            stats["athletes"] += 1
            stats["rows"] += rows
        after_id = ids[-1]
