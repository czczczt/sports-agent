from __future__ import annotations

from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, status

from app.api.auth import OptionalUserDep, check_captain_sport_scope
from app.modules.rating.dependencies import RatingServiceDep
from app.modules.rating.periods import MIN_YEAR, resolve_period
from app.modules.rating.schemas import RatingFormulaResponse, RatingPageResponse

router = APIRouter(prefix="/rating", tags=["rating"])


@router.get("", response_model=RatingPageResponse)
async def get_rating_endpoint(
    db: RatingServiceDep,
    current_user: OptionalUserDep,
    sport: str = Query("run", description="Вид спорта: run, ski, triathlon, trail"),
    as_of: date | None = Query(None, description="Срез на дату (только для капитана и админа)"),
    gender: str | None = Query(None, description="Пол: M или F (иначе — все)"),
    search: str | None = Query(None, description="Поиск по ФИО"),
    athlete_id: int | None = Query(None, description="Спортсмен, которого нужно подсветить («это вы»)"),
    age_from: int | None = Query(None, ge=0, le=120, description="Возраст от (включительно)"),
    age_to: int | None = Query(None, ge=0, le=120, description="Возраст до (включительно)"),
    date_from: date | None = Query(None, description="Начало произвольного периода"),
    date_to: date | None = Query(None, description="Конец произвольного периода"),
    employee: Literal["all", "confirmed", "active", "former"] = Query(
        "all", description="Статус сотрудника: all, confirmed, active (presumed+confirmed), former"
    ),
    period: str = Query(
        "rolling",
        description="Период: rolling (365 дней), год YYYY (run/triathlon/trail) или сезон ski_YYYY_YY (ski)",
    ),
    limit: int = Query(100, ge=1, le=500),
):
    clean_sport = sport.lower() if sport else "run"
    if clean_sport not in ("run", "ski", "triathlon", "trail"):
        clean_sport = "run"

    unprocessable = status.HTTP_422_UNPROCESSABLE_ENTITY
    if age_from is not None and age_to is not None and age_from > age_to:
        raise HTTPException(status_code=unprocessable, detail="age_from не может быть больше age_to")
    custom_range = date_from is not None or date_to is not None
    if custom_range and (as_of is not None or period.strip().lower() != "rolling"):
        raise HTTPException(
            status_code=unprocessable, detail="date_from/date_to нельзя сочетать с period и as_of"
        )
    if date_from is not None and date_to is not None and date_from > date_to:
        raise HTTPException(status_code=unprocessable, detail="date_from не может быть позже date_to")

    try:
        window = resolve_period(period, clean_sport)
    except ValueError as exc:
        raise HTTPException(status_code=unprocessable, detail=str(exc)) from exc
    if custom_range:
        window = (date_from or date(MIN_YEAR, 1, 1), date_to or date.today())
    if as_of is not None and window is not None:
        raise HTTPException(
            status_code=unprocessable,
            detail="as_of нельзя сочетать с архивным периодом",
        )

    if as_of is not None:
        if not current_user or current_user.role not in ("captain", "admin"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Срез на дату доступен только капитану и администратору",
            )
        if current_user.role == "captain":
            check_captain_sport_scope(current_user, clean_sport)

    clean_gender = gender if gender in ("M", "F") else None
    clean_search = (search or "").strip() or None
    return await db.page(
        sport=clean_sport,
        as_of=as_of,
        gender=clean_gender,
        search=clean_search,
        limit=limit,
        athlete_id=athlete_id,
        age_from=age_from,
        age_to=age_to,
        employee=employee,
        window=window,
    )


@router.get("/formula", response_model=RatingFormulaResponse)
async def get_rating_formula_endpoint(db: RatingServiceDep):
    return await db.norms()
