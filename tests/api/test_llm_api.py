"""API tests for the LLM endpoints and the health check's LLM entry."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.llm.base import TokenUsage
from backend.llm.errors import LLMRateLimitError, LLMUnavailableError
from tests.fakes import ScriptedProvider, reply


def use(app: FastAPI, provider: ScriptedProvider) -> TestClient:
    app.state.llm = provider
    return TestClient(app)


def test_status_reports_an_unconfigured_provider_without_leaking_anything(
    client: TestClient,
) -> None:
    response = client.get("/api/v1/llm/status")

    body = response.json()
    assert response.status_code == 200
    assert body["configured"] is False
    assert body["provider"] == "gemini"
    assert "GEMINI_API_KEY" in body["detail"]


def test_status_reports_a_configured_provider(app: FastAPI) -> None:
    client = use(app, ScriptedProvider(name="ollama", model="llama3.2"))

    body = client.get("/api/v1/llm/status").json()

    assert body == {"provider": "ollama", "model": "llama3.2", "configured": True, "detail": None}


def test_check_makes_a_real_call_and_reports_the_result(app: FastAPI) -> None:
    provider = ScriptedProvider([reply(" OK\n", usage=TokenUsage(11, 1))])
    client = use(app, provider)

    response = client.post("/api/v1/llm/check")

    body = response.json()
    assert response.status_code == 200
    assert body["reply"] == "OK"
    assert (body["provider"], body["model"]) == ("scripted", "test-model")
    assert (body["input_tokens"], body["output_tokens"]) == (11, 1)
    assert body["cached"] is False
    assert provider.calls == 1
    assert "Health check" in provider.received[0][1].content


def test_check_without_a_key_is_a_clear_503(client: TestClient) -> None:
    response = client.post("/api/v1/llm/check")

    error = response.json()["error"]
    assert response.status_code == 503
    assert error["code"] == "llm_not_configured"
    assert "GEMINI_API_KEY" in error["message"]


def test_a_rate_limit_becomes_a_429_with_the_standard_envelope(app: FastAPI) -> None:
    client = use(app, ScriptedProvider([LLMRateLimitError("Quota reached.", retry_after=30.0)]))

    response = client.post("/api/v1/llm/check")

    assert response.status_code == 429
    assert response.json()["error"]["code"] == "llm_rate_limited"
    assert response.json()["error"]["request_id"] == response.headers["X-Request-ID"]


def test_an_unreachable_provider_becomes_a_503(app: FastAPI) -> None:
    client = use(app, ScriptedProvider([LLMUnavailableError("Cannot reach ollama.")]))

    response = client.post("/api/v1/llm/check")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "llm_unavailable"


def test_health_reports_whether_the_llm_is_configured_without_calling_it(app: FastAPI) -> None:
    provider = ScriptedProvider(name="gemini")
    client = use(app, provider)

    body = client.get("/health").json()

    assert body["llm"] == "configured"
    assert body["llm_provider"] == "gemini"
    assert provider.calls == 0
