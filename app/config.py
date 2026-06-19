from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "RailAssist"
    environment: str = "development"
    log_level: str = "INFO"
    sentry_dsn: str | None = None

    database_url: str = "sqlite:///./railassist.db"

    scheduler_timezone: str = "Asia/Kolkata"
    status_refresh_enabled: bool = False
    refresh_interval_minutes: int = Field(default=30, ge=5)
    reminder_sweep_seconds: int = Field(default=60, ge=30)
    daily_summary_hour: int = Field(default=8, ge=0, le=23)
    daily_summary_minute: int = Field(default=0, ge=0, le=59)
    completion_grace_hours: int = Field(default=4, ge=0)

    telegram_bot_token: str | None = None
    telegram_admin_chat_id: int | None = None
    telegram_webhook_url: str | None = None
    telegram_webhook_path: str = "/telegram/webhook"
    telegram_webhook_secret: str | None = None

    cron_secret: str | None = None

    pnr_provider: Literal["mock", "http", "indianrailapi", "indianrail_official"] = "mock"
    pnr_http_endpoint: str | None = None
    pnr_http_method: Literal["GET", "POST"] = "GET"
    pnr_http_headers_json: str = "{}"
    pnr_http_pnr_param: str = "pnrNumber"
    pnr_http_timeout_seconds: int = Field(default=20, ge=5)

    indianrailapi_key: str | None = None
    indianrailapi_base_url: str = "https://indianrailapi.com/api/v2"

    @field_validator("telegram_webhook_path")
    @classmethod
    def webhook_path_must_start_with_slash(cls, value: str) -> str:
        return value if value.startswith("/") else f"/{value}"

    @property
    def telegram_webhook_full_url(self) -> str | None:
        if not self.telegram_webhook_url:
            return None
        return self.telegram_webhook_url.rstrip("/") + self.telegram_webhook_path


@lru_cache
def get_settings() -> Settings:
    return Settings()
