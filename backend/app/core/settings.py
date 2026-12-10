from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", extra="ignore", hide_input_in_errors=True
    )

    app_env: Literal["development", "test", "production"] = "development"
    database_url: str | None = Field(default=None, repr=False)
    cors_origins: list[str] = ["http://127.0.0.1:5173", "http://localhost:5173"]
    private_data_dir: Path = Path("private")

    event_slug: str | None = Field(default=None, pattern=r"^[a-z0-9][a-z0-9_-]{0,79}$")
    enable_synthetic: bool = False
    enable_partial_rehearsal: bool = False
    session_ttl_seconds: int = Field(default=14400, ge=60, le=86400)
    max_body_bytes: int = Field(default=32 * 1024, ge=1024, le=256 * 1024)
    stream_total_cap: int = Field(default=150, ge=1, le=2000)
    stream_ip_cap: int = Field(default=140, ge=1, le=2000)
    stream_session_cap: int = Field(default=2, ge=1, le=8)
    stream_heartbeat_seconds: float = Field(default=15, gt=0, le=20)
    stream_write_timeout_seconds: float = Field(default=10, gt=0, le=30)

    @model_validator(mode="after")
    def validate_configuration(self):
        for origin in self.cors_origins:
            url = urlsplit(origin)
            if (
                url.scheme not in {"http", "https"}
                or not url.hostname
                or "*" in origin
                or origin != f"{url.scheme}://{url.netloc}"
                or url.username is not None
            ):
                raise ValueError("CORS_ORIGINS must contain exact HTTP(S) origins")
            _ = url.port
        if self.database_url and make_url(self.database_url).drivername not in {
            "postgres",
            "postgresql",
            "postgresql+psycopg",
        }:
            raise ValueError("DATABASE_URL must use PostgreSQL")
        if self.enable_partial_rehearsal and (
            self.app_env == "production" or self.enable_synthetic
        ):
            raise ValueError(
                "Partial rehearsal requires a non-production event and a private pack"
            )
        if self.app_env == "production" and self.enable_synthetic:
            raise ValueError("Synthetic content is disabled in production")
        if self.app_env == "production" and (
            not self.database_url
            or not self.cors_origins
            or any(not origin.startswith("https://") for origin in self.cors_origins)
        ):
            raise ValueError("Production requires PostgreSQL and HTTPS origins")
        return self

    @property
    def sqlalchemy_url(self):
        if not self.database_url:
            return None
        return make_url(self.database_url).set(drivername="postgresql+psycopg")
