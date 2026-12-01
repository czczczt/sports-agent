
from pydantic import BaseModel


class AccessRequestOut(BaseModel):
    id: int
    username: str
    email: str | None = None
    role: str
    status: str
    first_name: str | None = None
    last_name: str | None = None
    middle_name: str | None = None
    birth_date: str | None = None
    city: str | None = None
    athlete_id: int | None = None
    candidate_athlete_id: int | None = None
    candidate_athlete_name: str | None = None
    created_at: str | None = None


class AccessRequestDecision(BaseModel):
    decision: str
    athlete_id: int | None = None
    create_athlete: bool | None = None
    comment: str | None = None


class PendingAccessRequestsCount(BaseModel):
    pending: int
