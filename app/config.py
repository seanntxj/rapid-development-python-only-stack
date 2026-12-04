"""Settings, loaded once from the environment and `.env`."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated

from fastapi import Depends
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    app_name: str = Field(default="Rapid Prototype", min_length=1)
    api_key: SecretStr = Field(min_length=16)
    ui_username: str = Field(min_length=1)
    ui_password: SecretStr = Field(min_length=8)
    openai_api_key: SecretStr = Field(min_length=1)
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = Field(min_length=1)
    llm_timeout_seconds: float = Field(default=60, gt=0)
    max_request_mb: int = Field(default=10, ge=1, le=100)
    database_url: str = f"sqlite:///{ROOT / 'app.db'}"


@lru_cache
def get_settings() -> Settings:
    return Settings()  # pyright: ignore[reportCallIssue]  (fields come from the environment)


AppSettings = Annotated[Settings, Depends(get_settings)]
