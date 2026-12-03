"""Unit tests for building the configured provider."""

import sys

import pytest

from backend.config import Settings
from backend.llm import LLMConfigurationError, LLMGateway, LLMMessage, create_llm_provider

MESSAGES = [LLMMessage("user", "Hi")]


def make(**overrides: object) -> Settings:
    return Settings(**overrides)  # type: ignore[arg-type]


def test_gemini_without_a_key_starts_but_explains_itself_when_used() -> None:
    llm = create_llm_provider(make())

    status = llm.status()
    assert isinstance(llm, LLMGateway)
    assert (status.provider, status.model, status.configured) == (
        "gemini",
        "gemini-2.5-flash",
        False,
    )
    assert status.detail is not None
    assert "GEMINI_API_KEY" in status.detail


async def test_calling_an_unconfigured_provider_raises_a_clear_error() -> None:
    llm = create_llm_provider(make())

    with pytest.raises(LLMConfigurationError, match="GEMINI_API_KEY"):
        await llm.generate(MESSAGES)
    with pytest.raises(LLMConfigurationError):
        _ = [fragment async for fragment in llm.stream(MESSAGES)]


def test_gemini_with_a_key_is_configured_and_never_reveals_it() -> None:
    llm = create_llm_provider(
        make(gemini_api_key="super-secret-key", gemini_model="gemini-2.5-flash")
    )

    status = llm.status()
    assert (status.provider, status.model, status.configured) == (
        "gemini",
        "gemini-2.5-flash",
        True,
    )
    assert "super-secret-key" not in repr(status)


def test_ollama_needs_no_key() -> None:
    llm = create_llm_provider(make(llm_provider="ollama", ollama_model="qwen3:8b"))

    status = llm.status()
    assert (status.provider, status.model, status.configured) == ("ollama", "qwen3:8b", True)


def test_a_missing_ollama_package_is_reported_with_the_fix(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "langchain_ollama", None)

    status = create_llm_provider(make(llm_provider="ollama")).status()

    assert not status.configured
    assert status.detail is not None
    assert "pip install" in status.detail


def test_the_gateway_policy_comes_from_settings() -> None:
    llm = create_llm_provider(
        make(llm_max_retries=5, llm_requests_per_minute=10, llm_cache_size=32, llm_temperature=0)
    )

    assert isinstance(llm, LLMGateway)
    assert llm.policy.max_retries == 5
    assert llm.policy.requests_per_minute == 10
    assert llm.policy.cache_size == 32
    assert llm.policy.cacheable


def test_answers_are_not_cached_when_the_temperature_is_above_zero() -> None:
    llm = create_llm_provider(make(llm_temperature=0.7))

    assert isinstance(llm, LLMGateway)
    assert not llm.policy.cacheable
