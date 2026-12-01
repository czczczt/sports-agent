"""Запуск повторной привязки: синхронно в потоке и отложенной задачей воркера."""

from __future__ import annotations

import logging
from typing import Any

import psycopg

from app.config import DATABASE_URL, normalize_postgres_url
from app.modules.matching.service import rating_groups, relink_unlinked
from app.modules.rating.recalculation import recalculate_rating_sync

logger = logging.getLogger(__name__)


def relink_and_recalculate(athlete_ids: list[int]) -> dict[str, Any]:
    """Привязывает ранее несвязанные строки к спортсменам и пересчитывает рейтинг затронутых видов."""
    with psycopg.connect(normalize_postgres_url(DATABASE_URL)) as conn:
        stats = relink_unlinked(conn, athlete_ids)
        conn.commit()
        groups = rating_groups(stats.sports)
        if groups:
            recalculate_rating_sync(conn, affected_sports=groups)
    return stats.as_dict()


async def enqueue_relink(athlete_ids: list[int]) -> None:
    """Откладывает повторную привязку задачей воркера; недоступность очереди логируется, ночной прогон подберёт."""
    if not athlete_ids:
        return
    from app.modules.runs.service import connection
    from app.worker import relink_athletes_task

    try:
        async with connection() as conn, conn.transaction():
            await relink_athletes_task.configure(connection=conn).defer_async(athlete_ids=athlete_ids)
    except psycopg.Error:
        logger.exception("Relink enqueue failed: %s", athlete_ids)
