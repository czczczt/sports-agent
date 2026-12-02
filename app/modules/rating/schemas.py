from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.core.schemas import EmployeeStatusStr


class RatingRow(BaseModel):
    rank: int
    athlete_id: int
    display_name: str
    birth_year: int | None = None
    gender: str | None = None
    club: str | None = None
    employee_status: str | None = None
    points: float
    best_points: float | None = None
    starts_count: int = 0
    rank_delta: int | None = Field(
        default=None,
        description=(
            "Изменение места относительно снимка за ~30 дней (положительное: вверх). "
            "Для архивных периодов (period=год или ski_YYYY_YY) всегда null."
        ),
    )


class RatingPageResponse(BaseModel):
    version_id: int | None = None
    published_at: datetime | None = None
    sport: str = "run"
    as_of: str | None = None
    period_start: str | None = None
    period_end: str | None = None
    rows: list[RatingRow]
    total: int
    me_row: RatingRow | None = None


class RatingNorm(BaseModel):
    distance_class: str
    gender: str
    value: float
    unit: str


class RunNormItem(BaseModel):
    year: int
    distance_class: str
    gender: str
    value: float
    unit: str


class RlPointsItem(BaseModel):
    athlete_id: int
    rl_season: str
    points: float
    details: dict[str, Any] = Field(default_factory=dict)
    computed_at: datetime | None = None


class RatingFormulaResponse(BaseModel):
    year: int
    norms: list[RatingNorm]
    period_start: str | None = None
    period_end: str | None = None


class VerifyQueueItem(BaseModel):
    athlete_id: int
    display_name: str
    first_name: str | None = None
    last_name: str | None = None
    middle_name: str | None = None
    gender: str | None = None
    birth_date: str | None = None
    birth_year: int | None = None
    sport: str = "run"
    rank: int
    points: float
    starts_count: int = 0
    employee_status: str | None = "presumed"
    review_reason: Literal["club_pattern_excluded"] | None = None
    linked_user_id: int | None = None
    linked_username: str | None = None
    linked_user_email: str | None = None


class VerifyQueueDecision(BaseModel):
    status: EmployeeStatusStr = Field(..., pattern="^(confirmed|former)$")
    comment: str | None = None


class VerifyQueueDecisionResponse(BaseModel):
    success: bool
    athlete_id: int
    new_status: str
    auto_blocked_user: bool = False
    message: str
