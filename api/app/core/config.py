"""Runtime configuration loaded from environment variables (12-factor)."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "AI Security Questionnaire Assistant"
    environment: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"
    # Name used in prompts and exports, e.g. "Brightpath Cloud (sample)".
    company_name: str = "our company"

    # Database. PostgreSQL in Docker / production; SQLite is allowed for local dev and tests.
    database_url: str = "sqlite:///./asqa.db"

    # Authentication: comma separated "role:token" pairs. Roles: viewer, editor, reviewer, admin.
    api_tokens: SecretStr = Field(
        default=SecretStr(""), validation_alias=AliasChoices("ASQA_API_TOKENS", "API_TOKENS")
    )
    cors_origins: str = "http://localhost:5173,http://localhost:8080"

    # Upload limits
    max_upload_mb: int = 10
    max_questions_per_questionnaire: int = 2000

    # Answer engine
    llm_provider: Literal["local", "openai_compatible"] = "local"
    llm_api_key: SecretStr = Field(
        default=SecretStr(""), validation_alias=AliasChoices("LLM_API_KEY", "OPENAI_API_KEY")
    )
    llm_base_url: str | None = Field(
        default=None, validation_alias=AliasChoices("LLM_BASE_URL", "OPENAI_BASE_URL")
    )
    llm_model: str = ""
    llm_temperature: float = 0.0
    llm_timeout_seconds: float = 60.0

    # Retrieval
    retrieval_top_k: int = 5
    chunk_size: int = 900
    chunk_overlap: int = 120

    # Reviewer workflow
    enforce_separation_of_duties: bool = True

    @field_validator("llm_base_url", mode="before")
    @classmethod
    def _blank_is_none(cls, v: object) -> object:
        return None if isinstance(v, str) and not v.strip() else v

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def llm_enabled(self) -> bool:
        return (
            self.llm_provider == "openai_compatible"
            and bool(self.llm_api_key.get_secret_value())
            and bool(self.llm_model)
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
