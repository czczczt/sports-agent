from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

CaptainSport = Literal["run", "ski", "biathlon", "triathlon", "trail"]


class UserOut(BaseModel):
    id: int | None = None
    username: str
    role: str
    status: str | None = "active"
    display_name: str
    athlete_id: int | None = None
    captain_sports: list[str] = Field(default_factory=list)


class LoginRequest(BaseModel):
    username: str
    password: str


class SessionOut(BaseModel):
    public_id: UUID
    created_at: datetime
    last_seen_at: datetime
    absolute_expires_at: datetime
    user_agent: str | None = None
    current: bool


class RegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=100)
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=10)
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    middle_name: str | None = None
    birth_date: str | None = None
    city: str | None = None
    consent: bool = Field(
        ..., description="Согласие на обработку персональных данных (обязательно True)"
    )
    consent_version: str | None = "v1.0"

    @field_validator("consent")
    @classmethod
    def validate_consent(cls, v: bool) -> bool:
        if not v:
            raise ValueError(
                "Регистрация без согласия на обработку персональных данных отклоняется"
            )
        return v


class PasswordResetRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)


class PasswordResetConfirm(BaseModel):
    token: str = Field(min_length=10)
    new_password: str = Field(min_length=10)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=10, max_length=128)


class AdminUserOut(BaseModel):
    id: int
    username: str
    email: str | None = None
    role: str
    status: str
    display_name: str | None = None
    athlete_id: int | None = None
    city: str | None = None
    captain_sports: list[str]
    created_at: str | None = None


class AdminUserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=100)
    email: str | None = Field(default=None, min_length=3, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=10, max_length=128)
    role: Literal["user", "captain", "admin"] = "user"
    display_name: str | None = Field(default=None, max_length=200)
    city: str | None = Field(default=None, max_length=100)
    athlete_id: int | None = Field(default=None, ge=1)
    captain_sports: list[CaptainSport] = Field(default_factory=list)
    status: Literal["active", "blocked"] = "active"

    @field_validator("username", "display_name", "city")
    @classmethod
    def strip_text(cls, v: str | None) -> str | None:
        v = v.strip() if v else v
        return v or None

    @field_validator("email")
    @classmethod
    def lower_email(cls, v: str | None) -> str | None:
        return v.strip().lower() if v else None

    @model_validator(mode="after")
    def check_captain_sports(self) -> "AdminUserCreate":
        if self.role != "captain" and self.captain_sports:
            raise ValueError("captain_sports допустимы только для роли captain")
        return self


class AdminUserUpdate(BaseModel):
    role: Literal["user", "captain", "admin"] | None = None
    status: Literal["active", "blocked"] | None = None
    display_name: str | None = None
    athlete_id: int | None = None
    captain_sports: list[CaptainSport] | None = None
