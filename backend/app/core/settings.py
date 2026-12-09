from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"
    database_url: str | None = None
    cors_origins: list[str] = ["http://127.0.0.1:5173", "http://localhost:5173"]
    private_data_dir: Path = Path("private")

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
