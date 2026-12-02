"""Модерация спорных привязок результатов к спортсменам (SPEC v1.3 §8.3)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from app.core.names import norm_name, split_fio
from app.core.repository import ReadRepository
from app.modules.matching.schemas import (
    CandidateOut,
    LinkDecision,
    LinkDecisionResult,
    LinkProposalOut,
    ProtocolRowOut,
)
from app.modules.rating.calculator import SPORT_SQL
from parser_running.normalize import format_display_name
from parser_running.normalize import is_sber_club as match_sber_club

PROPOSAL_SELECT = """
SELECT p.id, p.result_id, p.sport, p.status, p.created_at::text AS created_at, p.candidates,
       r.full_name_raw, r.bib, r.gender, r.age, r.birth_year, r.birth_date::text AS birth_date, r.city, r.region,
       r.club_raw, r.position AS place, COALESCE(r.chip_time_s, r.gun_time_s) AS time_s,
       c.name AS event_title, c.date_begin::text AS event_date, ra.name AS race_name,
       COALESCE(ra.source_url, c.primary_protocol_url) AS source_url,
       extract(year FROM c.date_begin)::int AS event_year
FROM link_proposal p
JOIN result r ON r.id = p.result_id
JOIN race ra ON ra.id = r.race_id
JOIN competition c ON c.id = ra.competition_id
"""

COUNT_SQL = """
SELECT count(*) FROM link_proposal p JOIN result r ON r.id = p.result_id
WHERE p.status = :status AND r.is_anonymized IS NOT TRUE
"""

PAGE_SQL = PROPOSAL_SELECT + """
WHERE p.status = :status AND r.is_anonymized IS NOT TRUE{filters}
ORDER BY p.id LIMIT :limit OFFSET :offset
"""

LOCK_SQL = PROPOSAL_SELECT + " WHERE p.id = :id FOR UPDATE OF p"

ATHLETES_SQL = """
SELECT id, display_name, birth_year, gender, city, employee_status FROM athlete
WHERE id = ANY(CAST(:ids AS bigint[]))
"""

LINK_SQL = """
INSERT INTO result_athlete(result_id, athlete_id, status, score, decided_by, decided_at)
VALUES (:result_id, :athlete_id, 'confirmed', :score, :user_id, now())
ON CONFLICT (result_id) DO NOTHING
"""

ALIAS_SQL = """
INSERT INTO athlete_alias(athlete_id, name_key, full_name, created_by)
VALUES (:athlete_id, :name_key, :full_name, :user_id)
ON CONFLICT (athlete_id, name_key) DO NOTHING
"""

CREATE_ATHLETE_SQL = """
INSERT INTO athlete(display_name, name_key, gender, birth_year, birth_date, city, region, club,
                    employee_status, last_name, first_name, middle_name, not_employee_since)
VALUES (:display_name, :name_key, :gender, :year, CAST(:birth_date AS date), :city, :region, :club,
        :status, :last_name, :first_name, :middle_name, CASE WHEN CAST(:status AS text) = 'not_employee' THEN now() END)
RETURNING id
"""

CLOSE_SQL = """
UPDATE link_proposal SET status = :status, decision = :decision, decided_by = :user_id,
       decided_at = now(), updated_at = now() WHERE id = :id
"""

PATTERNS_SQL = "SELECT kind, match, pattern FROM club_pattern ORDER BY id"

AUDIT_SQL = """
INSERT INTO audit_log(user_id, action, entity, entity_id, diff)
VALUES (:user_id, :action, 'result', :entity_id, CAST(:diff AS jsonb))
"""


class ModerationError(Exception):
    def __init__(self, status_code: int, detail: str, commit: bool = False):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail
        self.commit = commit


@dataclass(frozen=True)
class Actor:
    id: int
    role: str
    sports: tuple[str, ...]

    def may_see(self, sport: str) -> bool:
        return self.role == "admin" or sport.lower() in {item.lower() for item in self.sports}


def _filters(actor: Actor, sport: str | None) -> tuple[str, dict[str, Any]]:
    clauses, params = "", {"sport": sport, "sports": [item.lower() for item in actor.sports]}
    if actor.role != "admin":
        clauses += " AND p.sport = ANY(CAST(:sports AS text[]))"
    if sport:
        clauses += " AND p.sport = :sport"
    return clauses, {key: value for key, value in params.items() if f":{key}" in clauses}


class LinkModerationRepository(ReadRepository):
    async def count(self, actor: Actor, status: str = "pending", sport: str | None = None) -> int:
        filters, params = _filters(actor, sport)
        return await self.scalar(COUNT_SQL + filters, {"status": status, **params}) or 0

    async def page(self, actor: Actor, status: str, sport: str | None, limit: int, offset: int):
        filters, params = _filters(actor, sport)
        return await self.rows(
            PAGE_SQL.format(filters=filters), {"status": status, "limit": limit, "offset": offset, **params},
        )

    async def lock(self, proposal_id: int):
        return await self.row(LOCK_SQL, {"id": proposal_id})

    async def athletes(self, ids: list[int]) -> dict[int, Any]:
        if not ids:
            return {}
        return {row["id"]: row for row in await self.rows(ATHLETES_SQL, {"ids": ids})}

    async def athlete_sports(self, athlete_id: int) -> set[str]:
        rows = await self.rows(
            f"""SELECT DISTINCT lower({SPORT_SQL}) AS sport
                FROM result_athlete l
                JOIN result r ON r.id = l.result_id
                JOIN race ra ON ra.id = r.race_id
                JOIN competition c ON c.id = ra.competition_id
                WHERE l.athlete_id = :id""",
            {"id": athlete_id},
        )
        return {row["sport"] for row in rows}

    async def is_linked(self, result_id: int) -> bool:
        return bool(await self.scalar("SELECT 1 FROM result_athlete WHERE result_id = :id", {"id": result_id}))

    async def link(self, result_id: int, athlete_id: int, score: float | None, user_id: int) -> bool:
        result = await self.execute(
            LINK_SQL, {"result_id": result_id, "athlete_id": athlete_id, "score": score, "user_id": user_id},
        )
        return result.rowcount == 1

    async def alias(self, athlete_id: int, name_key: str, full_name: str, user_id: int) -> None:
        await self.execute(
            ALIAS_SQL, {"athlete_id": athlete_id, "name_key": name_key, "full_name": full_name, "user_id": user_id},
        )

    async def create_athlete(self, row: Any, status: str, year: int | None) -> int:
        name = row["full_name_raw"]
        created = await self.row(CREATE_ATHLETE_SQL, {
            "display_name": format_display_name(name) or name, "name_key": norm_name(name), "gender": row["gender"],
            "year": year, "birth_date": row["birth_date"], "city": row["city"], "region": row["region"],
            "club": row["club_raw"], "status": status,
            **dict(zip(("last_name", "first_name", "middle_name"), split_fio(format_display_name(name) or name), strict=True)),
        })
        return created["id"]

    async def is_sber(self, club_raw: str | None) -> bool:
        if not club_raw:
            return False
        patterns = tuple((row["kind"], row["match"], row["pattern"]) for row in await self.rows(PATTERNS_SQL))
        return match_sber_club(club_raw, patterns=patterns)

    async def close(self, proposal_id: int, status: str, decision: str, user_id: int) -> None:
        await self.execute(
            CLOSE_SQL, {"id": proposal_id, "status": status, "decision": decision, "user_id": user_id},
        )

    async def audit(self, user_id: int, action: str, entity_id: int, diff: dict) -> None:
        await self.execute(AUDIT_SQL, {
            "user_id": user_id, "action": action, "entity_id": entity_id,
            "diff": json.dumps(diff, ensure_ascii=False),
        })


def to_proposal(row: Any, athletes: dict[int, Any]) -> LinkProposalOut:
    candidates = [
        CandidateOut(
            athlete_id=item["athlete_id"], display_name=athletes[item["athlete_id"]]["display_name"],
            birth_year=athletes[item["athlete_id"]]["birth_year"], gender=athletes[item["athlete_id"]]["gender"],
            city=athletes[item["athlete_id"]]["city"], employee_status=athletes[item["athlete_id"]]["employee_status"],
            score=item["score"], breakdown=item.get("breakdown", {}),
            fields_used=item.get("fields_used", len(item.get("breakdown", {}))),
        )
        for item in row["candidates"] if item["athlete_id"] in athletes
    ]
    protocol = {key: row[key] for key in ProtocolRowOut.model_fields}
    return LinkProposalOut(
        id=row["id"], result_id=row["result_id"], sport=row["sport"], status=row["status"],
        created_at=row["created_at"], row=ProtocolRowOut(**protocol), candidates=candidates,
    )


async def list_proposals(
    repo: LinkModerationRepository, actor: Actor, status: str, sport: str | None, limit: int, offset: int,
) -> list[LinkProposalOut]:
    """Страница предложений привязки с кандидатами и разбивкой оценки."""
    rows = await repo.page(actor, status, sport, limit, offset)
    ids = sorted({item["athlete_id"] for row in rows for item in row["candidates"]})
    athletes = await repo.athletes(ids)
    return [to_proposal(row, athletes) for row in rows]


def _row_year(row: Any) -> int | None:
    if row["birth_year"] is not None:
        return row["birth_year"]
    if row["birth_date"]:
        return int(row["birth_date"][:4])
    if row["age"] is not None and row["event_year"] is not None:
        return row["event_year"] - row["age"]
    return None


async def _choose(
    repo: LinkModerationRepository, actor: Actor, proposal: Any, decision: LinkDecision,
) -> tuple[int, float | None]:
    scores = {item["athlete_id"]: item["score"] for item in proposal["candidates"]}
    if decision.action == "confirm":
        athlete_id = decision.athlete_id or (proposal["candidates"][0]["athlete_id"] if scores else None)
        if athlete_id not in scores:
            raise ModerationError(422, "Для подтверждения нужен один из предложенных кандидатов")
        return athlete_id, scores[athlete_id]
    if decision.athlete_id is None:
        raise ModerationError(422, "Не указан спортсмен")
    if decision.athlete_id not in await repo.athletes([decision.athlete_id]):
        raise ModerationError(404, "Спортсмен не найден")
    if decision.athlete_id not in scores and actor.role != "admin":
        sports = await repo.athlete_sports(decision.athlete_id)
        if not all(actor.may_see(sport) for sport in sports):
            raise ModerationError(403, "Доступ запрещён: у спортсмена есть старты вне видов спорта капитана")
    return decision.athlete_id, scores.get(decision.athlete_id)


async def apply_decision(
    repo: LinkModerationRepository, actor: Actor, proposal_id: int, decision: LinkDecision,
) -> tuple[LinkDecisionResult, int | None]:
    """Применяет решение модератора; возвращает результат и id спортсмена для повторной привязки."""
    proposal = await repo.lock(proposal_id)
    if proposal is None:
        raise ModerationError(404, "Предложение не найдено")
    if not actor.may_see(proposal["sport"]):
        raise ModerationError(403, "Доступ запрещён: предложение не относится к видам спорта капитана")
    if proposal["status"] != "pending":
        raise ModerationError(409, "Предложение уже обработано")
    if await repo.is_linked(proposal["result_id"]):
        await repo.close(proposal_id, "resolved", "already_linked", actor.id)
        raise ModerationError(409, "Результат уже привязан", commit=True)
    result_id = proposal["result_id"]
    if decision.action == "reject":
        await repo.close(proposal_id, "rejected", "reject", actor.id)
        diff = {"proposal_id": proposal_id, "candidates": proposal["candidates"]}
        await repo.audit(actor.id, "link_reject", result_id, diff)
        return LinkDecisionResult(id=proposal_id, status="rejected"), None
    score = None
    if decision.action == "new":
        status = decision.employee_status or ("presumed" if await repo.is_sber(proposal["club_raw"]) else "confirmed")
        athlete_id = await repo.create_athlete(proposal, status, _row_year(proposal))
    else:
        athlete_id, score = await _choose(repo, actor, proposal, decision)
        name = proposal["full_name_raw"]
        if name and norm_name(name):
            await repo.alias(athlete_id, norm_name(name), format_display_name(name) or name, actor.id)
    if not await repo.link(result_id, athlete_id, score, actor.id):
        raise ModerationError(409, "Результат уже привязан")
    await repo.close(proposal_id, "resolved", decision.action, actor.id)
    diff = {"proposal_id": proposal_id, "athlete_id": athlete_id, "score": score}
    await repo.audit(actor.id, f"link_{decision.action}", result_id, diff)
    return LinkDecisionResult(id=proposal_id, status="resolved", athlete_id=athlete_id), athlete_id
