from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

from app.config import (
    ALLOWED_ORIGINS,
    AUTH_SECRET_KEY,
    FRONTEND_BASE_URL,
    LOCKOUT_MINUTES,
    LOGIN_IP_MAX_FAILURES,
    LOGIN_IP_WINDOW_SECONDS,
    MAX_LOGIN_ATTEMPTS,
    SESSION_ABSOLUTE_DAYS,
    SESSION_IDLE_HOURS,
    TRUSTED_PROXIES,
    settings,
)
from app.core.email import send_password_reset_email
from app.modules.auth.dependencies import AuthServiceDep
from app.modules.auth.request_guard import (
    FailureRateLimiter,
    build_allowed_origins,
    client_ip,
    is_origin_allowed,
    parse_networks,
)
from app.modules.auth.schemas import (
    ChangePasswordRequest,
    LoginRequest,
    PasswordResetConfirm,
    PasswordResetRequest,
    RegisterRequest,
    SessionOut,
    UserOut,
)
from app.modules.auth.session_policy import (
    absolute_expiry,
    cookie_max_age,
    hash_session_token,
    is_session_expired,
    needs_touch,
    new_session_token,
    truncate_user_agent,
)

router = APIRouter(prefix="/auth", tags=["auth"])
logger = logging.getLogger(__name__)

SESSION_COOKIE_NAME = "sid"
CSRF_COOKIE_NAME = "csrf_token"
CSRF_HEADER_NAME = "X-CSRF-Token"
_UNSAFE_HTTP_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
_CSRF_EXEMPT_PATHS = frozenset({
    "/api/auth/login",
    "/api/auth/register",
    "/api/auth/password-reset-request",
    "/api/auth/password-reset",
})
_HASHER = PasswordHasher()
_ALLOWED_ORIGINS = build_allowed_origins(FRONTEND_BASE_URL, ALLOWED_ORIGINS)
_TRUSTED_PROXIES = parse_networks(TRUSTED_PROXIES)
LOGIN_LIMITER = FailureRateLimiter(LOGIN_IP_MAX_FAILURES, LOGIN_IP_WINDOW_SECONDS)


def validate_csrf_for_cookie_request(request: Request) -> JSONResponse | None:
    """Проверяет X-CSRF-Token при unsafe-запросе с cookie-сессией sid (SPEC v1.3 §12)."""
    if request.method.upper() not in _UNSAFE_HTTP_METHODS:
        return None
    if request.url.path in _CSRF_EXEMPT_PATHS:
        if not is_origin_allowed(request.headers, _ALLOWED_ORIGINS):
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={"detail": "Недопустимый источник запроса (Origin)"},
            )
        return None
    if not request.cookies.get(SESSION_COOKIE_NAME):
        return None

    csrf_cookie = request.cookies.get(CSRF_COOKIE_NAME) or ""
    csrf_header = request.headers.get(CSRF_HEADER_NAME) or ""
    if not csrf_cookie or not csrf_header or not hmac.compare_digest(csrf_cookie, csrf_header):
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={"detail": "Недействительный или отсутствующий CSRF-токен"},
        )
    return None


def _set_session_cookies(response: Response, token: str, csrf: str, max_age: int) -> None:
    for key, value, httponly in ((SESSION_COOKIE_NAME, token, True), (CSRF_COOKIE_NAME, csrf, False)):
        response.set_cookie(
            key=key,
            value=value,
            max_age=max_age,
            path="/",
            secure=settings.cookie_secure,
            httponly=httponly,
            samesite="lax",
        )


def _clear_session_cookies(response: Response) -> None:
    for key, httponly in ((SESSION_COOKIE_NAME, True), (CSRF_COOKIE_NAME, False)):
        response.delete_cookie(
            key=key, path="/", secure=settings.cookie_secure, httponly=httponly, samesite="lax"
        )


def _token_hash(token: str) -> str:
    return hash_session_token(token, AUTH_SECRET_KEY)


@dataclass(frozen=True)
class AuthContext:
    user: UserOut
    session_public_id: UUID


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail)


async def _build_user(conn: AuthServiceDep, user_row) -> UserOut:
    captain_sports: list[str] = []
    if user_row["role"] == "captain":
        captain_sports = await conn.get_captain_sports(user_row["id"])
    elif user_row["role"] == "admin":
        captain_sports = ["run", "ski", "biathlon", "triathlon", "trail"]

    return UserOut(
        id=user_row["id"],
        username=user_row["username"],
        role=user_row["role"],
        status=user_row["status"],
        display_name=user_row["display_name"] or user_row["username"],
        athlete_id=user_row["athlete_id"],
        captain_sports=captain_sports,
    )


async def _expire_session_best_effort(conn: AuthServiceDep, token_hash: str) -> None:
    try:
        await conn.revoke_session_by_hash(token_hash, "expired")
        await conn.commit()
    except SQLAlchemyError:
        logger.warning("Не удалось пометить сессию истёкшей", exc_info=True)
        await conn.rollback()


TOUCH_ATTEMPTS = 3


async def _touch_reliably(conn: AuthServiceDep, session_id: int, now: datetime) -> bool:
    # почему: под REPEATABLE READ конкурентное продление даёт сбой сериализации; откат начинает новый снимок и повтор видит чужое продление
    for attempt in range(1, TOUCH_ATTEMPTS + 1):
        try:
            await conn.touch_session(session_id, now)
            await conn.commit()
            return True
        except SQLAlchemyError:
            await conn.rollback()
            if attempt == TOUCH_ATTEMPTS:
                logger.warning("Не удалось продлить сессию %s за %s попыток", session_id, attempt, exc_info=True)
    return False


async def get_auth_context(
    conn: AuthServiceDep,
    request: Request,
    response: Response,
    sid: str | None = Cookie(None),
) -> AuthContext:
    if not sid:
        raise _unauthorized("Требуется авторизация")

    token_hash = _token_hash(sid)
    session_row = await conn.session_by_hash(token_hash)
    if session_row is None or session_row["revoked_at"] is not None:
        raise _unauthorized("Сессия недействительна")

    now = datetime.now(UTC)
    if is_session_expired(now, session_row["last_seen_at"], session_row["absolute_expires_at"], SESSION_IDLE_HOURS):
        await _expire_session_best_effort(conn, token_hash)
        raise _unauthorized("Сессия истекла")

    user_row = await conn.user_by_id(session_row["user_id"])
    if not user_row:
        raise _unauthorized("Пользователь не найден")

    if user_row["status"] != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Доступ закрыт: учётная запись заблокирована или ожидает подтверждения",
        )

    if user_row["athlete_id"]:
        emp_status = await conn.athlete_employee_status(user_row["athlete_id"])
        if emp_status == "not_employee":
            await conn.block_user(user_row["id"])
            await conn.revoke_user_sessions(user_row["id"], "not_employee")
            await conn.log_audit(
                user_id=user_row["id"],
                action="auto_block_not_employee",
                entity="app_user",
                entity_id=user_row["id"],
            )
            await conn.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Доступ закрыт: статус сотрудника снят (not_employee)",
            )

    if needs_touch(now, session_row["last_seen_at"]) and await _touch_reliably(conn, session_row["id"], now):
        _set_session_cookies(
            response,
            sid,
            request.cookies.get(CSRF_COOKIE_NAME) or secrets.token_urlsafe(32),
            cookie_max_age(now, now, session_row["absolute_expires_at"], SESSION_IDLE_HOURS),
        )

    return AuthContext(user=await _build_user(conn, user_row), session_public_id=session_row["public_id"])


AuthContextDep = Annotated[AuthContext, Depends(get_auth_context)]


async def get_current_user(context: AuthContextDep) -> UserOut:
    return context.user


async def get_optional_current_user(
    conn: AuthServiceDep,
    request: Request,
    response: Response,
    sid: str | None = Cookie(None),
) -> UserOut | None:
    if not sid:
        return None
    try:
        return (await get_auth_context(conn=conn, request=request, response=response, sid=sid)).user
    except HTTPException:
        return None


def check_captain_sport_scope(
    user: UserOut, sport: str | None, action_desc: str = "действие"
) -> None:
    if user.role == "admin":
        return
    if user.role != "captain":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Доступ запрещён: требуются права капитана или администратора",
        )
    effective = (sport or "run").lower()
    if effective not in [s.lower() for s in user.captain_sports]:
        sports_str = (
            ", ".join(user.captain_sports)
            if user.captain_sports
            else "нет назначенных видов"
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Доступ запрещён: {action_desc} доступно только для видов спорта капитана ({sports_str})",
        )


CurrentUserDep = Annotated[UserOut, Depends(get_current_user)]
OptionalUserDep = Annotated[UserOut | None, Depends(get_optional_current_user)]


async def require_admin(user: CurrentUserDep) -> UserOut:
    if user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Доступ запрещён: требуется роль администратора",
        )
    return user


async def require_captain_or_admin(user: CurrentUserDep) -> UserOut:
    if user.role not in ("captain", "admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Доступ запрещён: требуется роль капитана или администратора",
        )
    return user


AdminDep = Annotated[UserOut, Depends(require_admin)]
CaptainOrAdminDep = Annotated[UserOut, Depends(require_captain_or_admin)]


class StatusResponse(BaseModel):
    status: str


class MessageResponse(StatusResponse):
    message: str


class RegistrationResponse(MessageResponse):
    user_id: int


class RevokedResponse(StatusResponse):
    revoked: int


@router.post("/login", response_model=UserOut)
async def login(
    conn: AuthServiceDep,
    credentials: LoginRequest,
    request: Request,
    response: Response,
    sid: str | None = Cookie(None),
) -> UserOut:
    ip = client_ip(request, _TRUSTED_PROXIES)
    retry_after = LOGIN_LIMITER.acquire(ip)
    if retry_after:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Слишком много неудачных попыток входа. Попробуйте позже.",
            headers={"Retry-After": str(retry_after)},
        )

    user_row = await conn.login_user(credentials.username, credentials.username)
    if not user_row:
        raise _unauthorized("Неверный логин или пароль")

    now_utc = datetime.now(UTC)
    if user_row["locked_until"] and user_row["locked_until"] > now_utc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Учётная запись временно заблокирована из-за частых неудачных попыток входа. Попробуйте позже.",
        )

    try:
        await asyncio.to_thread(
            _HASHER.verify, user_row["password_hash"], credentials.password
        )
    except (VerificationError, InvalidHashError):
        updated = await conn.record_failed_login(
            user_row["id"],
            max_attempts=MAX_LOGIN_ATTEMPTS,
            lockout_minutes=LOCKOUT_MINUTES,
        )
        await conn.commit()
        if updated and updated["locked_until"] and updated["locked_until"] > now_utc:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Превышено число попыток входа ({MAX_LOGIN_ATTEMPTS}). Доступ временно заблокирован на {LOCKOUT_MINUTES} минут.",
            )
        raise _unauthorized("Неверный логин или пароль")

    LOGIN_LIMITER.release(ip)

    if (user_row["failed_logins"] or 0) > 0 or user_row["locked_until"]:
        await conn.reset_failed_logins(user_row["id"])
        await conn.commit()

    if user_row["status"] == "pending":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Ваша заявка на регистрацию находится на рассмотрении",
        )
    if user_row["status"] != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Доступ закрыт: учётная запись заблокирована",
        )

    if user_row["athlete_id"]:
        emp_status = await conn.login_employee_status(user_row["athlete_id"])
        if emp_status == "not_employee":
            await conn.block_login_user(user_row["id"])
            await conn.revoke_user_sessions(user_row["id"], "not_employee")
            await conn.log_audit(
                user_id=user_row["id"],
                action="auto_block_not_employee",
                entity="app_user",
                entity_id=user_row["id"],
            )
            await conn.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Доступ закрыт: статус сотрудника снят (not_employee)",
            )

    if sid:
        await conn.revoke_session_by_hash(_token_hash(sid), "relogin")
    token = new_session_token()
    absolute_expires_at = absolute_expiry(now_utc, SESSION_ABSOLUTE_DAYS)
    await conn.create_session(
        user_row["id"],
        _token_hash(token),
        absolute_expires_at,
        truncate_user_agent(request.headers.get("user-agent")),
        now_utc,
    )
    user = await _build_user(conn, user_row)
    await conn.commit()

    _set_session_cookies(
        response,
        token,
        secrets.token_urlsafe(32),
        cookie_max_age(now_utc, now_utc, absolute_expires_at, SESSION_IDLE_HOURS),
    )
    return user


@router.post("/logout", response_model=StatusResponse)
async def logout(
    conn: AuthServiceDep,
    response: Response,
    sid: str | None = Cookie(None),
) -> dict[str, str]:
    if sid:
        await conn.revoke_session_by_hash(_token_hash(sid), "logout")
        await conn.commit()

    _clear_session_cookies(response)
    return {"status": "ok"}


@router.post("/logout-all", response_model=RevokedResponse)
async def logout_all(conn: AuthServiceDep, context: AuthContextDep, response: Response) -> dict:
    revoked = await conn.revoke_user_sessions(context.user.id, "logout_all")
    await conn.commit()
    _clear_session_cookies(response)
    return {"status": "ok", "revoked": revoked}


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(
    body: ChangePasswordRequest, conn: AuthServiceDep, context: AuthContextDep
) -> Response:
    user_id = context.user.id
    creds = await conn.credentials_by_id(user_id)
    now_utc = datetime.now(UTC)
    if creds is None:
        raise _unauthorized("Пользователь не найден")
    if creds["locked_until"] and creds["locked_until"] > now_utc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Учётная запись временно заблокирована из-за частых неудачных попыток. Попробуйте позже.",
        )
    try:
        await asyncio.to_thread(_HASHER.verify, creds["password_hash"], body.current_password)
    except (VerificationError, InvalidHashError):
        updated = await conn.record_failed_login(
            user_id, max_attempts=MAX_LOGIN_ATTEMPTS, lockout_minutes=LOCKOUT_MINUTES
        )
        await conn.commit()
        if updated and updated["locked_until"] and updated["locked_until"] > now_utc:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Превышено число попыток ({MAX_LOGIN_ATTEMPTS}). Доступ временно заблокирован на {LOCKOUT_MINUTES} минут.",
            )
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Неверный текущий пароль")

    if body.new_password == body.current_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Новый пароль должен отличаться от текущего"
        )

    new_hash = await asyncio.to_thread(_HASHER.hash, body.new_password)
    await conn.update_user_password(user_id, new_hash)
    await conn.invalidate_reset_tokens(user_id)
    await conn.revoke_user_sessions(user_id, "password_changed", context.session_public_id)
    await conn.log_audit(user_id=user_id, action="password_change", entity="app_user", entity_id=user_id)
    await conn.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=UserOut)
async def me(user: CurrentUserDep) -> UserOut:
    return user


@router.get("/sessions", response_model=list[SessionOut])
async def list_sessions(conn: AuthServiceDep, context: AuthContextDep) -> list[SessionOut]:
    now = datetime.now(UTC)
    rows = await conn.list_active_sessions(context.user.id, now, now - timedelta(hours=SESSION_IDLE_HOURS))
    return [SessionOut(**row, current=row["public_id"] == context.session_public_id) for row in rows]


@router.post("/sessions/revoke-others", response_model=RevokedResponse)
async def revoke_other_sessions(conn: AuthServiceDep, context: AuthContextDep) -> dict:
    revoked = await conn.revoke_user_sessions(context.user.id, "revoke_others", context.session_public_id)
    await conn.commit()
    return {"status": "ok", "revoked": revoked}


@router.delete("/sessions/{public_id}", response_model=StatusResponse)
async def revoke_session(
    public_id: UUID, conn: AuthServiceDep, context: AuthContextDep, response: Response
) -> dict[str, str]:
    if not await conn.revoke_own_session(context.user.id, public_id, "revoked_by_user"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Сессия не найдена")
    await conn.commit()
    if public_id == context.session_public_id:
        _clear_session_cookies(response)
    return {"status": "ok"}


@router.post("/register", response_model=RegistrationResponse, status_code=status.HTTP_201_CREATED)
async def register(
    conn: AuthServiceDep,
    data: RegisterRequest,
):
    existing = await conn.registration_exists(data.username, data.email)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Пользователь с таким логином или email уже существует",
        )

    pwd_hash = await asyncio.to_thread(_HASHER.hash, data.password)
    display_name = f"{data.last_name} {data.first_name}".strip()

    parsed_birth_date = None
    if data.birth_date:
        from datetime import date

        try:
            parsed_birth_date = date.fromisoformat(data.birth_date)
        except ValueError:
            parsed_birth_date = None

    row = await conn.create_registration(
        data.username,
        data.email,
        pwd_hash,
        display_name,
        data.first_name,
        data.last_name,
        data.middle_name,
        parsed_birth_date,
        data.city,
        data.consent_version,
    )

    await conn.log_audit(
        user_id=row["id"],
        action="registration_request",
        entity="app_user",
        entity_id=row["id"],
        diff=json.dumps(
            {
                "username": data.username,
                "email": data.email,
                "city": data.city,
                "consent_version": data.consent_version,
            },
            ensure_ascii=False,
        ),
    )
    await conn.commit()

    return {
        "status": "pending",
        "message": "Заявка на доступ успешно подана и ожидает подтверждения капитаном или администратором",
        "user_id": row["id"],
    }


@router.post("/password-reset-request", response_model=MessageResponse)
async def request_password_reset(
    conn: AuthServiceDep,
    body: PasswordResetRequest,
):
    user_row = await conn.user_by_email(body.email)
    if user_row and user_row["status"] == "active":
        raw_token = secrets.token_urlsafe(32)
        thash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        expires_at = datetime.now(UTC) + timedelta(hours=1)
        await conn.create_password_reset_token(user_row["id"], thash, expires_at)
        await conn.log_audit(
            user_id=user_row["id"],
            action="password_reset_request",
            entity="app_user",
            entity_id=user_row["id"],
        )
        await conn.commit()
        await send_password_reset_email(body.email, raw_token)

    return {
        "status": "ok",
        "message": "Если указанный адрес зарегистрирован, ссылка для сброса пароля отправлена на почту",
    }


@router.post("/password-reset", response_model=MessageResponse)
async def confirm_password_reset(
    conn: AuthServiceDep,
    body: PasswordResetConfirm,
):
    thash = hashlib.sha256(body.token.encode("utf-8")).hexdigest()
    reset_row = await conn.get_valid_reset_token(thash)
    if not reset_row:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Недействительный или истёкший токен сброса пароля",
        )

    new_hash = await asyncio.to_thread(_HASHER.hash, body.new_password)
    await conn.update_user_password(reset_row["user_id"], new_hash)
    await conn.mark_reset_token_used(reset_row["id"])
    await conn.invalidate_reset_tokens(reset_row["user_id"])
    await conn.revoke_user_sessions(reset_row["user_id"], "password_reset")
    await conn.log_audit(
        user_id=reset_row["user_id"],
        action="password_reset_confirm",
        entity="app_user",
        entity_id=reset_row["user_id"],
    )
    await conn.commit()

    return {
        "status": "ok",
        "message": "Пароль успешно изменён. Теперь вы можете войти в систему с новым паролем.",
    }
