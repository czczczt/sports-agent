from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

BASE_DIR = Path(__file__).resolve().parent.parent


def normalize_postgres_url(value: str) -> str:
    if make_url(value).drivername not in {
        "postgres",
        "postgresql",
        "postgresql+asyncpg",
    }:
        raise ValueError("DATABASE_URL must be a PostgreSQL URL")
    return "postgresql:" + value.split(":", 1)[1]


LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


def cookie_config_warnings(frontend_base_url: str, cookie_secure: bool) -> list[str]:
    """Возвращает предупреждения о несовместимых FRONTEND_BASE_URL и COOKIE_SECURE."""
    parts = urlsplit(frontend_base_url)
    if parts.scheme == "https" and not cookie_secure:
        return ["FRONTEND_BASE_URL использует https, а COOKIE_SECURE=false: cookie сессии уйдут без флага Secure"]
    if parts.scheme == "http" and cookie_secure and (parts.hostname or "") not in LOCAL_HOSTS:
        return ["COOKIE_SECURE=true при http-адресе FRONTEND_BASE_URL вне localhost: браузер не сохранит cookie сессии"]
    return []


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    database_url: str = Field(min_length=1, repr=False)
    auth_secret_key: str = Field(min_length=32, repr=False)
    app_host: str = "127.0.0.1"
    app_port: int = Field(default=8000, ge=1, le=65535)
    gigachat_credentials: str = Field(default="", repr=False)
    gigachat_scope: str = "GIGACHAT_API_PERS"
    gigachat_model: str = "GigaChat"
    gigachat_verify_ssl: bool = True
    recipe_agent_provider: Literal["gigachat", "ollama", "vllm"] = "gigachat"
    recipe_agent_model: str = ""
    recipe_agent_base_url: str = ""
    recipe_agent_api_key: str = Field(default="", repr=False)
    recipe_raw_root: Path = BASE_DIR / "parser_running" / "data" / "raw"
    auto_apply_safe_repairs: bool = True

    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = Field(default="", repr=False)
    smtp_from: str = "noreply@sbersport.local"
    smtp_use_tls: bool = True
    max_login_attempts: int = 5
    lockout_minutes: int = 15
    frontend_base_url: str = "http://127.0.0.1:8000"
    raw_ttl_days: int = 90
    not_employee_anonymize_grace_days: int = Field(default=7, ge=1)
    session_idle_hours: int = Field(default=12, ge=1)
    session_absolute_days: int = Field(default=30, ge=1)
    cookie_secure: bool = True
    allowed_origins: str = ""
    trusted_proxies: str = ""
    login_ip_max_failures: int = Field(default=20, ge=1)
    login_ip_window_seconds: int = Field(default=900, ge=1)

    @field_validator("auth_secret_key")
    @classmethod
    def secret_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("AUTH_SECRET_KEY must not be blank")
        return value

    @field_validator("database_url")
    @classmethod
    def postgres_only(cls, value: str) -> str:
        return normalize_postgres_url(value)


settings = Settings()
DATABASE_URL = settings.database_url
AUTH_SECRET_KEY = settings.auth_secret_key
APP_HOST = settings.app_host
APP_PORT = settings.app_port
GIGACHAT_CREDENTIALS = settings.gigachat_credentials
GIGACHAT_SCOPE = settings.gigachat_scope
GIGACHAT_MODEL = settings.gigachat_model
GIGACHAT_VERIFY_SSL = settings.gigachat_verify_ssl
SMTP_HOST = settings.smtp_host
SMTP_PORT = settings.smtp_port
SMTP_USER = settings.smtp_user
SMTP_PASSWORD = settings.smtp_password
SMTP_FROM = settings.smtp_from
SMTP_USE_TLS = settings.smtp_use_tls
MAX_LOGIN_ATTEMPTS = settings.max_login_attempts
LOCKOUT_MINUTES = settings.lockout_minutes
FRONTEND_BASE_URL = settings.frontend_base_url
RAW_TTL_DAYS = settings.raw_ttl_days
NOT_EMPLOYEE_ANONYMIZE_GRACE_DAYS = settings.not_employee_anonymize_grace_days
SESSION_IDLE_HOURS = settings.session_idle_hours
SESSION_ABSOLUTE_DAYS = settings.session_absolute_days
COOKIE_SECURE = settings.cookie_secure
ALLOWED_ORIGINS = settings.allowed_origins
TRUSTED_PROXIES = settings.trusted_proxies
LOGIN_IP_MAX_FAILURES = settings.login_ip_max_failures
LOGIN_IP_WINDOW_SECONDS = settings.login_ip_window_seconds
