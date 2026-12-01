"""Модерация привязок результатов к спортсменам для админа и капитана (SPEC v1.3 §8.2, §8.3)."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Response

from app.api.auth import CaptainOrAdminDep
from app.core.pagination import PAGE_HEADERS_RESPONSES, set_page_headers
from app.core.postgres import SessionDep
from app.modules.matching.jobs import enqueue_relink
from app.modules.matching.moderation import (
    Actor,
    LinkModerationRepository,
    ModerationError,
    apply_decision,
    list_proposals,
)
from app.modules.matching.schemas import (
    LinkDecision,
    LinkDecisionResult,
    LinkGroupDecision,
    LinkGroupDecisionResult,
    LinkProposalOut,
    LinkSkipped,
    PendingLinksCount,
)

router = APIRouter(prefix="/admin/link-moderation", tags=["link-moderation"])


def _actor(user) -> Actor:
    return Actor(id=user.id, role=user.role, sports=tuple(user.captain_sports))


@router.get("", response_model=list[LinkProposalOut], responses=PAGE_HEADERS_RESPONSES)
async def list_link_proposals(
    current_user: CaptainOrAdminDep,
    session: SessionDep,
    response: Response,
    status: Literal["pending", "rejected", "resolved"] = Query("pending"),
    sport: str | None = Query(None),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    """Очередь спорных привязок: строка протокола и кандидаты с разбивкой оценки (SPEC §8.3)."""
    actor, repo = _actor(current_user), LinkModerationRepository(session)
    if actor.role != "admin" and sport and not actor.may_see(sport):
        raise HTTPException(status_code=403, detail="Доступ запрещён: вид спорта не назначен капитану")
    set_page_headers(response, await repo.count(actor, status, sport), limit, offset)
    return await list_proposals(repo, actor, status, sport, limit, offset)


@router.get("/pending-count", response_model=PendingLinksCount)
async def pending_links_count(current_user: CaptainOrAdminDep, session: SessionDep):
    """Число спорных привязок в очереди в пределах видов спорта пользователя."""
    return PendingLinksCount(pending=await LinkModerationRepository(session).count(_actor(current_user)))


@router.post("/{proposal_id}/decision", response_model=LinkDecisionResult)
async def decide_link(proposal_id: int, payload: LinkDecision, current_user: CaptainOrAdminDep, session: SessionDep):
    """Подтвердить, выбрать другого спортсмена, создать нового или отклонить привязку (SPEC §8.3)."""
    repo = LinkModerationRepository(session)
    try:
        result, athlete_id = await apply_decision(repo, _actor(current_user), proposal_id, payload)
    except ModerationError as error:
        await (session.commit() if error.commit else session.rollback())
        raise HTTPException(status_code=error.status_code, detail=error.detail) from error
    await session.commit()
    await enqueue_relink([athlete_id] if athlete_id else [])
    return result


@router.post("/decisions", response_model=LinkGroupDecisionResult)
async def decide_links(payload: LinkGroupDecision, current_user: CaptainOrAdminDep, session: SessionDep):
    """Групповое действие: подтвердить лучшего кандидата, создать новых или отклонить; сбой одной не отменяет остальные."""
    repo, actor = LinkModerationRepository(session), _actor(current_user)
    decision = LinkDecision(action=payload.action)
    applied: list[LinkDecisionResult] = []
    skipped: list[LinkSkipped] = []
    athletes: list[int] = []
    for proposal_id in dict.fromkeys(payload.ids):
        try:
            result, athlete_id = await apply_decision(repo, actor, proposal_id, decision)
        except ModerationError as error:
            await (session.commit() if error.commit else session.rollback())
            skipped.append(LinkSkipped(id=proposal_id, reason=error.detail))
            continue
        await session.commit()
        applied.append(result)
        if athlete_id:
            athletes.append(athlete_id)
    await enqueue_relink(sorted(set(athletes)))
    return LinkGroupDecisionResult(applied=applied, skipped=skipped)
