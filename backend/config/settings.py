"""Environment-driven application settings."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Environment = Literal["development", "testing", "production"]
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
LLMProviderName = Literal["gemini", "ollama"]


class Settings(BaseSettings):
    """Runtime configuration.

    Values are read from environment variables (or a local ``.env`` file).
    Settings for later phases (LLM providers, query limits) are added when those
    phases are built, so this class only contains what the code uses today.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "AI Business Analyst Assistant"
    environment: Environment = "development"
    log_level: LogLevel = "INFO"
    log_json: bool = False
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])
    database_url: str = "sqlite:///./datasets/retail.db"
    database_upload_dir: str = "./datasets/uploads"
    database_upload_max_size_bytes: int = Field(
        default=50 * 1024 * 1024,
        ge=1,
    )

    # LLM: which provider to use and how calls are protected (see docs/llm-gateway.md).
    llm_provider: LLMProviderName = "gemini"
    llm_temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    llm_timeout_seconds: float = Field(default=60.0, gt=0)
    llm_max_retries: int = Field(default=3, ge=0, le=10)
    llm_requests_per_minute: int = Field(default=0, ge=0)  # 0 = no client-side limit
    llm_cache_size: int = Field(default=256, ge=0)  # 0 disables the response cache
    llm_cache_ttl_seconds: float = Field(default=3600.0, gt=0)

    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-2.5-flash"
    gemini_thinking_budget: int | None = (
        0  # 0 turns model "thinking" off; empty/none = model default
    )

    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2"
    ollama_reasoning: bool | None = None  # set false for Qwen 3 or DeepSeek-R1 distills

    # SQL safety: retry limit for generated SQL that fails validation (see
    # backend/sql_safety). 1 initial attempt + this many retries = the max total.
    sql_max_retries: int = Field(default=3, ge=0, le=10)
    # SQL safety: read-only execution limits (Checkpoint 8E).
    sql_row_limit: int = Field(default=1000, ge=1)
    sql_timeout_seconds: float = Field(default=10.0, gt=0)

    # Analysis (Phase 9, Checkpoint 9D): the maximum number of SQL queries
    # RootCauseAnalyzer may issue for one root-cause question — the primary
    # trend query plus up to this many minus 1 per-dimension breakdowns. Each
    # query still goes through the full sql_max_retries-bounded validation
    # pipeline above, so this bounds LLM calls and latency, not SQL safety.
    analysis_max_queries: int = Field(default=4, ge=1, le=10)

    @field_validator("log_level", mode="before")
    @classmethod
    def _normalize_log_level(cls, value: object) -> object:
        """Accept ``info`` as well as ``INFO``."""
        return value.upper() if isinstance(value, str) else value

    @field_validator("gemini_thinking_budget", "ollama_reasoning", "gemini_api_key", mode="before")
    @classmethod
    def _empty_means_unset(cls, value: object) -> object:
        """Treat an empty value or the word ``none`` in .env as "not set"."""
        if isinstance(value, str) and value.strip().lower() in {"", "none"}:
            return None
        return value


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings instance (cached)."""
    return Settings()
