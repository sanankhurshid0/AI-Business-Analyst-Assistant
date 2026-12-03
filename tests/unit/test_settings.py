"""Unit tests for environment-driven settings."""

import pytest
from pydantic import ValidationError

from backend.config import Settings, get_settings

ENV_KEYS = (
    "LLM_PROVIDER",
    "GEMINI_API_KEY",
    "GEMINI_MODEL",
    "GEMINI_THINKING_BUDGET",
    "OLLAMA_MODEL",
    "OLLAMA_REASONING",
    "APP_NAME",
    "ENVIRONMENT",
    "LOG_LEVEL",
    "LOG_JSON",
    "CORS_ORIGINS",
    "DATABASE_URL",
)


def test_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ENV_KEYS:
        monkeypatch.delenv(key, raising=False)

    settings = Settings()

    assert settings.app_name == "AI Business Analyst Assistant"
    assert settings.environment == "development"
    assert settings.log_level == "INFO"
    assert settings.log_json is False
    assert settings.cors_origins == ["http://localhost:5173"]
    assert settings.database_url == "sqlite:///./datasets/retail.db"


def test_environment_variables_override_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("LOG_JSON", "true")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///other.db")
    monkeypatch.setenv("CORS_ORIGINS", '["https://a.example", "https://b.example"]')

    settings = Settings()

    assert settings.environment == "production"
    assert settings.log_json is True
    assert settings.database_url == "sqlite:///other.db"
    assert settings.cors_origins == ["https://a.example", "https://b.example"]


def test_log_level_is_case_insensitive(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LOG_LEVEL", "debug")

    assert Settings().log_level == "DEBUG"


def test_invalid_environment_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings.model_validate({"environment": "staging"})


def test_get_settings_is_cached() -> None:
    get_settings.cache_clear()

    assert get_settings() is get_settings()


def test_llm_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ENV_KEYS:
        monkeypatch.delenv(key, raising=False)

    settings = Settings()

    assert settings.llm_provider == "gemini"
    assert settings.gemini_model == "gemini-2.5-flash"
    assert settings.gemini_api_key is None
    assert settings.gemini_thinking_budget == 0
    assert settings.llm_temperature == 0
    assert settings.llm_max_retries == 3
    assert settings.ollama_model == "llama3.2"
    assert settings.ollama_reasoning is None


def test_llm_settings_come_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("OLLAMA_MODEL", "qwen3:8b")
    monkeypatch.setenv("OLLAMA_REASONING", "false")
    monkeypatch.setenv("LLM_REQUESTS_PER_MINUTE", "10")

    settings = Settings()

    assert settings.llm_provider == "ollama"
    assert settings.ollama_model == "qwen3:8b"
    assert settings.ollama_reasoning is False
    assert settings.llm_requests_per_minute == 10


@pytest.mark.parametrize("blank", ["", "none", "None"])
def test_blank_optional_llm_settings_mean_unset(
    monkeypatch: pytest.MonkeyPatch, blank: str
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", blank)
    monkeypatch.setenv("GEMINI_THINKING_BUDGET", blank)
    monkeypatch.setenv("OLLAMA_REASONING", blank)

    settings = Settings()

    assert settings.gemini_api_key is None
    assert settings.gemini_thinking_budget is None
    assert settings.ollama_reasoning is None


def test_the_api_key_never_appears_in_text_output(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "super-secret-key")

    settings = Settings()

    assert settings.gemini_api_key is not None
    assert settings.gemini_api_key.get_secret_value() == "super-secret-key"
    assert "super-secret-key" not in repr(settings)
    assert "super-secret-key" not in settings.model_dump_json()


@pytest.mark.parametrize(
    ("name", "value"),
    [("LLM_PROVIDER", "openai"), ("LLM_TEMPERATURE", "5"), ("LLM_MAX_RETRIES", "-1")],
)
def test_invalid_llm_settings_are_rejected(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    monkeypatch.setenv(name, value)

    with pytest.raises(ValidationError):
        Settings()


def test_sql_max_retries_defaults_to_three(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SQL_MAX_RETRIES", raising=False)

    assert Settings().sql_max_retries == 3


def test_sql_max_retries_comes_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SQL_MAX_RETRIES", "5")

    assert Settings().sql_max_retries == 5


def test_sql_max_retries_rejects_a_negative_value(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SQL_MAX_RETRIES", "-1")

    with pytest.raises(ValidationError):
        Settings()
