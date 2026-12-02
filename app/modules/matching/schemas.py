from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field

from app.core.schemas import normalize_employee_status

EmployeeStatusChoice = Annotated[
    Literal["presumed", "confirmed", "former"], BeforeValidator(normalize_employee_status)
]


class CandidateOut(BaseModel):
    athlete_id: int
    display_name: str
    birth_year: int | None = None
    gender: str | None = None
    city: str | None = None
    employee_status: str | None = None
    score: float
    breakdown: dict[str, float] = Field(default_factory=dict)
    fields_used: int | None = None


class ProtocolRowOut(BaseModel):
    full_name_raw: str | None = None
    bib: str | None = None
    gender: str | None = None
    age: int | None = None
    birth_year: int | None = None
    birth_date: str | None = None
    city: str | None = None
    club_raw: str | None = None
    place: int | None = None
    time_s: float | None = None
    event_title: str | None = None
    event_date: str | None = None
    race_name: str | None = None
    source_url: str | None = None


class LinkProposalOut(BaseModel):
    id: int
    result_id: int
    sport: str
    status: str
    created_at: str | None = None
    row: ProtocolRowOut
    candidates: list[CandidateOut]


class LinkDecision(BaseModel):
    action: Literal["confirm", "other", "new", "reject"]
    athlete_id: int | None = Field(None, description="Для other обязателен; для confirm — кандидат вместо лучшего")
    employee_status: EmployeeStatusChoice | None = Field(
        None, description="Для new: по умолчанию presumed для клуба Сбера и confirmed для остальных"
    )


class LinkGroupDecision(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=200)
    action: Literal["confirm", "new", "reject"]


class LinkDecisionResult(BaseModel):
    id: int
    status: str
    athlete_id: int | None = None


class LinkSkipped(BaseModel):
    id: int
    reason: str


class LinkGroupDecisionResult(BaseModel):
    applied: list[LinkDecisionResult]
    skipped: list[LinkSkipped]


class PendingLinksCount(BaseModel):
    pending: int
