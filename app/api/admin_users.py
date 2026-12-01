"""Роутер для управления пользователями, ролями и видами спорта капитанов (SPEC v1.3 §2, §3.5, §5).

Капитану изменение ролей и пользователей ЗАПРЕЩЕНО (403 Forbidden).
Только администратор (AdminDep) может просматривать и менять роли.
Все действия логируются в audit_log.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Response, status
from sqlalchemy.exc import IntegrityError

from app.api.auth import _HASHER, AdminDep
from app.core.pagination import PAGE_HEADERS_RESPONSES, set_page_headers
from app.core.postgres import SessionDep
from app.core.repository import ReadRepository
from app.modules.auth.schemas import AdminUserCreate, AdminUserOut, AdminUserUpdate
from app.modules.auth.service import revoke_user_sessions

router = APIRouter(prefix="/admin/users", tags=["admin-users"])


class AdminUsersRepository(ReadRepository):
    @staticmethod
    def _filters(role: str | None, status_filter: str | None) -> tuple[str, dict[str, Any]]:
        clauses = []
        params: dict[str, Any] = {}
        if role:
            clauses.append("u.role = :role")
            params["role"] = role
        if status_filter and status_filter != "all":
            clauses.append("u.status = :status_filter")
            params["status_filter"] = status_filter
        return (f"WHERE {' AND '.join(clauses)}" if clauses else ""), params

    async def count_users(self, role: str | None = None, status_filter: str | None = None) -> int:
        where_str, params = self._filters(role, status_filter)
        return await self.scalar(f"SELECT count(*) FROM app_user u {where_str}", params) or 0

    async def list_users(
        self, role: str | None = None, status_filter: str | None = None, limit: int = 50, offset: int = 0
    ) -> list[dict[str, Any]]:
        where_str, params = self._filters(role, status_filter)
        params.update({"limit": limit, "offset": offset})
        sql = f"""
            SELECT u.id, u.username, u.email, u.role, u.status, u.display_name,
                   u.athlete_id, u.city, u.created_at
            FROM app_user u
            {where_str}
            ORDER BY u.id ASC
            LIMIT :limit OFFSET :offset
        """
        rows = await self.rows(sql, params)
        result = []
        for r in rows:
            sports = await self.get_captain_sports(r["id"])
            item = dict(r)
            item["captain_sports"] = sports
            item["created_at"] = str(r["created_at"]) if r["created_at"] else None
            result.append(item)
        return result

    async def get_user_detail(self, user_id: int) -> dict[str, Any] | None:
        row = await self.row(
            """
            SELECT u.id, u.username, u.email, u.role, u.status, u.display_name,
                   u.athlete_id, u.city, u.created_at
            FROM app_user u
            WHERE u.id = :user_id
            """,
            {"user_id": user_id},
        )
        if not row:
            return None
        res = dict(row)
        res["captain_sports"] = await self.get_captain_sports(user_id)
        res["created_at"] = str(row["created_at"]) if row["created_at"] else None
        return res

    async def find_conflicts(self, username: str, email: str | None) -> list[str]:
        rows = await self.rows(
            "SELECT username, email FROM app_user WHERE lower(username) = lower(:username)"
            " OR (CAST(:email AS text) IS NOT NULL AND lower(email) = CAST(:email AS text))",
            {"username": username, "email": email},
        )
        conflicts = set()
        for r in rows:
            if r["username"].lower() == username.lower():
                conflicts.add("username")
            if email and (r["email"] or "").lower() == email:
                conflicts.add("email")
        return sorted(conflicts)

    async def athlete_exists(self, athlete_id: int) -> bool:
        return await self.scalar("SELECT 1 FROM athlete WHERE id = :id", {"id": athlete_id}) is not None

    async def create_user(self, data: dict[str, Any]) -> int:
        row = await self.row(
            """
            INSERT INTO app_user (username, email, password_hash, role, status, display_name, city, athlete_id,
                                  approved_by, approved_at)
            VALUES (:username, :email, :password_hash, :role, :status, :display_name, :city, :athlete_id,
                    :approved_by, NOW())
            RETURNING id
            """,
            data,
        )
        return row["id"]

    async def get_captain_sports(self, user_id: int) -> list[str]:
        rows = await self.rows(
            "SELECT sport FROM captain_sport WHERE user_id = :user_id ORDER BY sport",
            {"user_id": user_id},
        )
        return [r["sport"] for r in rows if r["sport"]]

    async def set_captain_sports(self, user_id: int, sports: list[str]) -> None:
        await self.execute("DELETE FROM captain_sport WHERE user_id = :user_id", {"user_id": user_id})
        for sport in sports:
            norm_sport = sport.strip().lower()
            if norm_sport:
                await self.execute(
                    "INSERT INTO captain_sport (user_id, sport) VALUES (:user_id, :sport) ON CONFLICT DO NOTHING",
                    {"user_id": user_id, "sport": norm_sport},
                )

    async def update_user(self, user_id: int, updates: dict[str, Any]) -> None:
        set_clauses = []
        params: dict[str, Any] = {"user_id": user_id}
        for k, v in updates.items():
            set_clauses.append(f"{k} = :{k}")
            params[k] = v

        if set_clauses:
            sql = f"UPDATE app_user SET {', '.join(set_clauses)} WHERE id = :user_id"
            await self.execute(sql, params)

    async def log_audit(
        self,
        user_id: int | None,
        action: str,
        entity: str,
        entity_id: int | None = None,
        diff: dict | None = None,
    ) -> None:
        await self.execute(
            """
            INSERT INTO audit_log (user_id, action, entity, entity_id, diff, created_at)
            VALUES (:user_id, :action, :entity, :entity_id, CAST(:diff AS jsonb), NOW())
            """,
            {
                "user_id": user_id,
                "action": action,
                "entity": entity,
                "entity_id": entity_id,
                "diff": json.dumps(diff or {}),
            },
        )


@router.get("", response_model=list[AdminUserOut], responses=PAGE_HEADERS_RESPONSES)
async def list_admin_users(
    current_user: AdminDep,
    session: SessionDep,
    response: Response,
    role: str | None = Query(None, description="Фильтр по роли"),
    status_filter: str | None = Query(None, alias="status", description="Фильтр по статусу"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    """Список пользователей и их ролей. Доступно только администратору (SPEC v1.3 §2)."""
    repo = AdminUsersRepository(session)
    users = await repo.list_users(role=role, status_filter=status_filter, limit=limit, offset=offset)
    set_page_headers(response, await repo.count_users(role, status_filter), limit, offset)
    return [AdminUserOut(**u) for u in users]


@router.post("", response_model=AdminUserOut, status_code=status.HTTP_201_CREATED)
async def create_admin_user(
    data: AdminUserCreate,
    current_user: AdminDep,
    session: SessionDep,
):
    """Создание пользователя администратором (SPEC v1.3 §2). 409 при занятом логине или email."""
    repo = AdminUsersRepository(session)
    conflicts = await repo.find_conflicts(data.username, data.email)
    if conflicts:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Пользователь с таким {' и '.join('логином' if c == 'username' else 'email' for c in conflicts)}"
            " уже существует",
        )
    if data.athlete_id is not None and not await repo.athlete_exists(data.athlete_id):
        raise HTTPException(status_code=422, detail="Спортсмен не найден")

    password_hash = await asyncio.to_thread(_HASHER.hash, data.password)
    try:
        user_id = await repo.create_user(
            {
                "username": data.username,
                "email": data.email,
                "password_hash": password_hash,
                "role": data.role,
                "status": data.status,
                "display_name": data.display_name,
                "city": data.city,
                "athlete_id": data.athlete_id,
                "approved_by": current_user.id,
            }
        )
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Пользователь с таким логином или email уже существует"
        ) from None
    if data.captain_sports:
        await repo.set_captain_sports(user_id, data.captain_sports)

    await repo.log_audit(
        user_id=current_user.id,
        action="create_user",
        entity="app_user",
        entity_id=user_id,
        diff={
            "created": data.model_dump(exclude={"password"}),
            "admin": current_user.username,
        },
    )
    await session.commit()
    created = await repo.get_user_detail(user_id)
    return AdminUserOut(**created)


@router.get("/{user_id}", response_model=AdminUserOut)
async def get_admin_user(
    user_id: int,
    current_user: AdminDep,
    session: SessionDep,
):
    """Карточка пользователя с ролями и видами спорта капитана (SPEC v1.3 §2)."""
    repo = AdminUsersRepository(session)
    user = await repo.get_user_detail(user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Пользователь не найден")
    return AdminUserOut(**user)


@router.patch("/{user_id}", response_model=AdminUserOut)
async def update_admin_user(
    user_id: int,
    data: AdminUserUpdate,
    current_user: AdminDep,
    session: SessionDep,
):
    """Назначение ролей и видов спорта капитана. Доступно только администратору (SPEC v1.3 §2, §3.5)."""
    repo = AdminUsersRepository(session)
    existing = await repo.get_user_detail(user_id)
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Пользователь не найден")

    raw_data = data.model_dump(exclude_unset=True)
    updates: dict[str, Any] = {}

    if "role" in raw_data:
        updates["role"] = raw_data["role"]
    if "status" in raw_data:
        updates["status"] = raw_data["status"]
    if "display_name" in raw_data:
        updates["display_name"] = raw_data["display_name"]
    if "athlete_id" in raw_data:
        updates["athlete_id"] = raw_data["athlete_id"]

    if updates:
        await repo.update_user(user_id, updates)

    if "role" in updates and updates["role"] != existing["role"]:
        await revoke_user_sessions(session, user_id, "role_changed")
    if "status" in updates and updates["status"] != "active":
        await revoke_user_sessions(session, user_id, "status_changed")

    if "captain_sports" in raw_data and raw_data["captain_sports"] is not None:
        await repo.set_captain_sports(user_id, raw_data["captain_sports"])

    await repo.log_audit(
        user_id=current_user.id,
        action="update_user_roles",
        entity="app_user",
        entity_id=user_id,
        diff={
            "updates": raw_data,
            "old": {
                "role": existing["role"],
                "status": existing["status"],
                "captain_sports": existing["captain_sports"],
            },
            "admin": current_user.username,
        },
    )
    await session.commit()

    updated = await repo.get_user_detail(user_id)
    return AdminUserOut(**updated)
