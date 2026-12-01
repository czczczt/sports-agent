from fastapi import APIRouter, HTTPException, Query

from app.api.auth import CurrentUserDep
from app.modules.events.dependencies import EventServiceDep
from app.modules.events.schemas import CompetitionDistribution, RacePageResponse, RaceProtocolItem

router = APIRouter(prefix="/races", tags=["races"])


def _is_privileged(user) -> bool:
    return user.role in ("admin", "captain")


@router.get("/{race_id}", response_model=RacePageResponse)
async def get_race_page_endpoint(
    current_user: CurrentUserDep,
    db: EventServiceDep,
    race_id: int,
    search: str | None = Query(
        None, description="Поиск по фамилии или стартовому номеру (bib)"
    ),
    athlete_id: int | None = Query(
        None, description="ID спортсмена для подсветки «это вы»"
    ),
    employees_only: bool = Query(
        False, description="Показывать только сотрудников Сбера (SPEC v1.3 §10.2)"
    ),
):
    page = await db.get_race_page(
        race_id=race_id,
        search_query=search,
        athlete_id=athlete_id,
        employees_only=employees_only,
        privileged=_is_privileged(current_user),
        viewer_athlete_id=current_user.athlete_id,
    )
    if not page:
        raise HTTPException(status_code=404, detail="Дистанция не найдена")
    return page


@router.get("/{race_id}/results", response_model=list[RaceProtocolItem])
async def get_race_results_endpoint(
    current_user: CurrentUserDep,
    db: EventServiceDep,
    race_id: int,
    search: str | None = Query(
        None, description="Поиск по фамилии или стартовому номеру (bib)"
    ),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    employees_only: bool = Query(
        False, description="Показывать только сотрудников Сбера (SPEC v1.3 §10.2)"
    ),
):
    results = await db.get_race_results(
        race_id=race_id,
        search_query=search,
        limit=limit,
        offset=offset,
        employees_only=employees_only,
        privileged=_is_privileged(current_user),
    )
    return results


@router.get("/{race_id}/competition", response_model=CompetitionDistribution)
async def get_race_competition_endpoint(
    current_user: CurrentUserDep,
    db: EventServiceDep,
    race_id: int,
    athlete_id: int | None = Query(
        None, description="ID спортсмена для подсветки в распределении"
    ),
):
    athlete_id = await db.resolve_highlight_athlete(
        athlete_id, _is_privileged(current_user), current_user.athlete_id
    )
    competition = await db.get_race_competition(race_id=race_id, athlete_id=athlete_id)
    if not competition:
        raise HTTPException(
            status_code=404, detail="Дистанция или результаты не найдены"
        )
    return competition
