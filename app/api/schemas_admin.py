from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.setting_specs import SettingKey, validate_setting_value


class AdminSettingItem(BaseModel):
    key: str
    value: Any
    value_type: Literal["integer", "number", "string"] | None = None
    minimum: float | None = None
    maximum: float | None = None
    choices: list[str] | None = None
    updated_at: str | None = None
    updated_by: int | None = None


class AdminSettingUpdate(BaseModel):
    key: SettingKey
    value: Any

    @model_validator(mode="after")
    def check_value(self) -> "AdminSettingUpdate":
        self.value = validate_setting_value(self.key, self.value)
        return self


class AdminSourceOut(BaseModel):
    id: int
    name: str
    base_url: str | None = None
    platform: str | None = None
    enabled: bool = True
    priority: int = 100
    sport_types: str | None = None


class AdminSourceUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=100)
    platform: str | None = Field(default=None, description="Адаптер из app.pipeline.sources.SOURCE_CONFIG")
    enabled: bool | None = None
    priority: int | None = None
    sport_types: str | None = None
    base_url: str | None = None

    @field_validator("name")
    @classmethod
    def check_name(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = v.strip()
        if not v:
            raise ValueError("Название источника не может быть пустым")
        return v

    @field_validator("platform")
    @classmethod
    def check_platform(cls, v: str | None) -> str | None:
        if v is None:
            return v
        from app.pipeline.sources import SOURCE_CONFIG

        platforms = sorted({config[1] for config in SOURCE_CONFIG.values()})
        if v not in platforms:
            raise ValueError(f"Неизвестная платформа: {v}. Допустимы: {', '.join(platforms)}")
        return v


class CaptainNotEmployeeItem(BaseModel):
    audit_id: int
    athlete_id: int
    athlete_name: str | None = None
    moderator_username: str
    old_status: str | None = None
    new_status: str = "not_employee"
    created_at: str
    comment: str | None = None


class AdminSummaryResponse(BaseModel):
    captain_not_employee_changes: list[CaptainNotEmployeeItem]
    pending_access_requests_count: int = 0
    pending_reports_count: int = 0
    unverified_top_n_count: int = 0
    trails_without_elevation_count: int = 0
    failed_adapters_count: int = 0
