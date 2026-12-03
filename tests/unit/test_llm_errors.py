"""Unit tests for turning SDK exceptions into LLM errors."""

import pytest
from google.genai.errors import ClientError, ServerError
from ollama import ResponseError

from backend.llm.errors import (
    LLMConfigurationError,
    LLMError,
    LLMRateLimitError,
    LLMRequestError,
    LLMUnavailableError,
    classify_exception,
)


def _gemini_429(delay: str | None = "49s") -> ClientError:
    details: list[dict[str, str]] = []
    if delay:
        details.append({"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": delay})
    body = {
        "error": {
            "code": 429,
            "status": "RESOURCE_EXHAUSTED",
            "message": "Quota",
            "details": details,
        }
    }
    return ClientError(429, body)


def classify(exc: BaseException, provider: str = "gemini") -> LLMError:
    return classify_exception(exc, provider=provider, model="m", base_url="http://localhost:11434")


def test_rate_limit_carries_the_servers_retry_delay() -> None:
    error = classify(_gemini_429("49s"))

    assert isinstance(error, LLMRateLimitError)
    assert error.retryable
    assert error.retry_after == 49.0
    assert error.status_code == 429
    assert "49" in error.message


def test_rate_limit_without_a_delay_has_no_retry_after() -> None:
    error = classify(_gemini_429(None))

    assert isinstance(error, LLMRateLimitError)
    assert error.retry_after is None


def test_retry_delay_can_come_from_the_message_text() -> None:
    error = classify(RuntimeError("429 Too many requests. Please retry in 12.5s."))

    assert isinstance(error, LLMRateLimitError)
    assert error.retry_after == 12.5


def test_classification_follows_the_exception_chain() -> None:
    try:
        try:
            raise _gemini_429()
        except ClientError as inner:
            raise RuntimeError("wrapper without a status") from inner
    except RuntimeError as wrapper:
        assert isinstance(classify(wrapper), LLMRateLimitError)


@pytest.mark.parametrize(
    "exc",
    [
        ClientError(401, {"error": {"code": 401, "status": "UNAUTHENTICATED", "message": "no"}}),
        ClientError(403, {"error": {"code": 403, "status": "PERMISSION_DENIED", "message": "no"}}),
        ClientError(
            400,
            {
                "error": {
                    "code": 400,
                    "status": "INVALID_ARGUMENT",
                    "message": "API key not valid. Please pass a valid API key.",
                }
            },
        ),
    ],
)
def test_bad_credentials_are_configuration_errors(exc: ClientError) -> None:
    error = classify(exc)

    assert isinstance(error, LLMConfigurationError)
    assert not error.retryable
    assert "API key" in error.message


def test_missing_ollama_model_tells_the_user_how_to_get_it() -> None:
    error = classify(ResponseError("model 'llama3.2' not found", 404), provider="ollama")

    assert isinstance(error, LLMConfigurationError)
    assert "ollama pull m" in error.message


def test_unreachable_ollama_is_unavailable_and_names_the_address() -> None:
    error = classify(ConnectionError("Failed to connect"), provider="ollama")

    assert isinstance(error, LLMUnavailableError)
    assert error.retryable
    assert "http://localhost:11434" in error.message


@pytest.mark.parametrize(
    "exc",
    [
        ServerError(
            503, {"error": {"code": 503, "status": "UNAVAILABLE", "message": "overloaded"}}
        ),
        ServerError(500, {"error": {"code": 500, "status": "INTERNAL", "message": "oops"}}),
        TimeoutError("timed out"),
    ],
)
def test_server_errors_and_timeouts_are_retryable(exc: BaseException) -> None:
    error = classify(exc)

    assert isinstance(error, LLMUnavailableError)
    assert error.retryable


def test_other_client_errors_are_not_retryable() -> None:
    error = classify(
        ClientError(400, {"error": {"code": 400, "status": "INVALID_ARGUMENT", "message": "bad"}})
    )

    assert isinstance(error, LLMRequestError)
    assert not error.retryable


def test_unknown_failures_are_generic_and_not_retryable() -> None:
    error = classify(ValueError("surprise"))

    assert type(error) is LLMError
    assert not error.retryable
    assert "ValueError" in error.message


def test_an_llm_error_passes_through_unchanged() -> None:
    original = LLMUnavailableError("down")

    assert classify(original) is original


def test_errors_map_to_api_status_codes() -> None:
    assert LLMRateLimitError("x").status_code == 429
    assert LLMConfigurationError("x").status_code == 503
    assert LLMUnavailableError("x").status_code == 503
    assert LLMRequestError("x").status_code == 502
