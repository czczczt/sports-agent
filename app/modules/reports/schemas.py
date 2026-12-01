
from pydantic import BaseModel


class ReportCreateRequest(BaseModel):
    kind: str
    athlete_id: int | None = None
    result_id: int | None = None
    event_id: int | None = None
    url: str | None = None
    message: str


class ReportDecisionRequest(BaseModel):
    decision: str
    moderator_comment: str | None = None


class ReportOut(BaseModel):
    id: int
    kind: str
    user_id: int | None = None
    athlete_id: int | None = None
    result_id: int | None = None
    event_id: int | None = None
    url: str | None = None
    message: str | None = None
    status: str
    decided_by: str | None = None
    decided_at: str | None = None
    moderator_comment: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
