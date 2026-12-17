"""Queue a reviewed correction without modifying the published race."""

from app.modules.runs.service import connection


async def queue_correction(race_id, revision, updates, user_id, diff):
    from app.worker import correct_trail_task

    async with connection() as conn, conn.transaction():
        return await correct_trail_task.configure(
            connection=conn, lock=f"trail:{race_id}", queueing_lock=f"trail:{race_id}",
        ).defer_async(race_id=race_id, revision=revision, updates=updates, user_id=user_id, diff=diff)
