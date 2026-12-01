"""Паттерны детектора клуба Сбера: список, правка, отчёт и перезапуск (SPEC §8.1). Только администратор."""

from __future__ import annotations

import json
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Response, status
from procrastinate.exceptions import AlreadyEnqueued
from pydantic import BaseModel, StringConstraints, model_validator
from sqlalchemy.exc import IntegrityError

from app.api.auth import AdminDep
from app.core.postgres import SessionDep
from app.core.repository import ReadRepository
from app.modules.matching import clubs
from app.modules.runs.service import connection
from parser_running.normalize import translit

router = APIRouter(prefix="/admin/club-patterns", tags=["admin-club-patterns"])

RERUN_TASK = "app.worker.rerun_club_detector_task"
MIN_PATTERN_LENGTH = {"substring": 3, "word": 2}
MATCH_TITLE = {"substring": "подстрока", "word": "целое слово"}
PatternText = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, min_length=1, max_length=100)]


class ClubPatternCreate(BaseModel):
    kind: Literal["include", "exclude"]
    match: Literal["substring", "word"]
    pattern: PatternText

    @model_validator(mode="after")
    def check_length(self) -> "ClubPatternCreate":
        minimum = MIN_PATTERN_LENGTH[self.match]
        if not translit(self.pattern):
            raise ValueError("Паттерн пуст после транслитерации (только ь или ъ)")
        if len(self.pattern) < minimum:
            raise ValueError(
                f"Паттерн слишком короткий: для режима «{MATCH_TITLE[self.match]}» нужно минимум {minimum} симв."
            )
        return self


class ClubPatternOut(BaseModel):
    id: int
    kind: Literal["include", "exclude"]
    match: Literal["substring", "word"]
    pattern: str
    created_by: str | None = None
    created_at: str | None = None


class ClubStat(BaseModel):
    club: str
    rows: int
    athletes: int


class ClubReport(BaseModel):
    matched: list[ClubStat]
    near_misses: list[ClubStat]


class RerunStatus(BaseModel):
    job_status: Literal["todo", "doing", "succeeded", "failed", "cancelled", "aborting", "aborted"] | None = None
    finished_at: str | None = None
    summary: dict[str, Any] | None = None


class ClubPatternsRepository(ReadRepository):
    async def list_patterns(self) -> list[dict[str, Any]]:
        rows = await self.rows(
            """
            SELECT p.id, p.kind, p.match, p.pattern, u.username AS created_by, p.created_at
            FROM club_pattern p LEFT JOIN app_user u ON u.id = p.created_by
            ORDER BY p.kind DESC, p.match, p.pattern
            """
        )
        return [{**r, "created_at": str(r["created_at"])} for r in rows]

    async def add(self, data: ClubPatternCreate, user_id: int) -> int:
        return await self.scalar(
            """
            INSERT INTO club_pattern(kind, match, pattern, created_by)
            VALUES (:kind, :match, :pattern, :user_id) RETURNING id
            """,
            {**data.model_dump(), "user_id": user_id},
        )

    async def remove(self, pattern_id: int) -> dict[str, Any] | None:
        row = await self.row(
            "DELETE FROM club_pattern WHERE id = :id RETURNING kind, match, pattern", {"id": pattern_id}
        )
        return dict(row) if row else None

    async def pattern_triples(self) -> list[tuple[str, str, str]]:
        return [(r["kind"], r["match"], r["pattern"]) for r in await self.rows(
            "SELECT kind, match, pattern FROM club_pattern ORDER BY id")]

    async def club_stats(self) -> list[dict[str, Any]]:
        return [dict(r) for r in await self.rows(clubs.CLUB_STATS_SQL)]

    async def rerun_status(self) -> dict[str, Any]:
        job = await self.row(
            "SELECT status FROM procrastinate_jobs WHERE task_name = :task ORDER BY id DESC LIMIT 1",
            {"task": RERUN_TASK},
        )
        last = await self.row(
            """
            SELECT diff, created_at FROM audit_log WHERE action = 'club_detector_rerun'
            ORDER BY id DESC LIMIT 1
            """
        )
        return {
            "job_status": job["status"] if job else None,
            "finished_at": str(last["created_at"]) if last else None,
            "summary": last["diff"] if last else None,
        }

    async def log_audit(self, user_id: int, action: str, entity_id: int | None, diff: dict) -> None:
        await self.execute(
            """
            INSERT INTO audit_log (user_id, action, entity, entity_id, diff, created_at)
            VALUES (:user_id, :action, 'club_pattern', :entity_id, CAST(:diff AS jsonb), NOW())
            """,
            {"user_id": user_id, "action": action, "entity_id": entity_id, "diff": json.dumps(diff, ensure_ascii=False)},
        )


@router.get("", response_model=list[ClubPatternOut])
async def list_club_patterns(current_user: AdminDep, session: SessionDep):
    """Список паттернов детектора клуба."""
    return await ClubPatternsRepository(session).list_patterns()


@router.post("", response_model=ClubPatternOut, status_code=status.HTTP_201_CREATED)
async def add_club_pattern(data: ClubPatternCreate, current_user: AdminDep, session: SessionDep):
    """Добавляет паттерн детектора клуба (include или стоп-лист)."""
    repo = ClubPatternsRepository(session)
    try:
        pattern_id = await repo.add(data, current_user.id)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Такой паттерн уже есть") from None
    await repo.log_audit(current_user.id, "club_pattern_add", pattern_id, {**data.model_dump(), "admin": current_user.username})
    await session.commit()
    clubs.invalidate()
    return next(p for p in await repo.list_patterns() if p["id"] == pattern_id)


@router.delete("/{pattern_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_club_pattern(pattern_id: int, current_user: AdminDep, session: SessionDep):
    """Удаляет паттерн детектора клуба."""
    repo = ClubPatternsRepository(session)
    removed = await repo.remove(pattern_id)
    if removed is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Паттерн не найден")
    await repo.log_audit(current_user.id, "club_pattern_delete", pattern_id, {**removed, "admin": current_user.username})
    await session.commit()
    clubs.invalidate()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/report", response_model=ClubReport)
async def club_report(current_user: AdminDep, session: SessionDep):
    """Отчёт: названия клубов, на которые сработал детектор, и почти попавшие (есть «сб»/«sb»)."""
    repo = ClubPatternsRepository(session)
    return clubs.split_clubs(await repo.club_stats(), await repo.pattern_triples())


@router.get("/rerun", response_model=RerunStatus)
async def rerun_status(current_user: AdminDep, session: SessionDep):
    """Состояние последнего перезапуска детектора."""
    return await ClubPatternsRepository(session).rerun_status()


@router.post("/rerun", response_model=RerunStatus, status_code=status.HTTP_202_ACCEPTED)
async def rerun_detector(current_user: AdminDep, session: SessionDep):
    """Ставит в очередь перезапуск детектора по всем необезличенным строкам."""
    from app.worker import rerun_club_detector_task

    try:
        async with connection() as conn, conn.transaction():
            await rerun_club_detector_task.configure(
                connection=conn, queueing_lock="club-detector-rerun"
            ).defer_async(user_id=current_user.id)
    except AlreadyEnqueued:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Перезапуск уже в очереди") from None
    return {"job_status": "todo"}
