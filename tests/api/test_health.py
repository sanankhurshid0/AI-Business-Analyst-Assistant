"""API tests for the health endpoint and request-context middleware."""

import logging
import re

import pytest
from fastapi.testclient import TestClient

from backend import __version__
from backend.config import Settings
from backend.main import create_app


def test_health_returns_ok(client: TestClient, settings: Settings) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": settings.app_name,
        "version": __version__,
        "environment": "testing",
        "database": "ok",
        "llm": "not_configured",
        "llm_provider": "gemini",
    }


def test_response_includes_generated_request_id(client: TestClient) -> None:
    response = client.get("/health")

    assert re.fullmatch(r"[0-9a-f]{32}", response.headers["X-Request-ID"])


def test_valid_incoming_request_id_is_echoed(client: TestClient) -> None:
    response = client.get("/health", headers={"X-Request-ID": "client-supplied-123"})

    assert response.headers["X-Request-ID"] == "client-supplied-123"


@pytest.mark.parametrize("bad_id", ["has spaces!", "x" * 200])
def test_unsafe_incoming_request_id_is_replaced(client: TestClient, bad_id: str) -> None:
    response = client.get("/health", headers={"X-Request-ID": bad_id})

    assert response.headers["X-Request-ID"] != bad_id
    assert re.fullmatch(r"[0-9a-f]{32}", response.headers["X-Request-ID"])


def test_request_completion_is_logged(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, logger="backend.middleware.request_context"):
        client.get("/health")

    record = next(r for r in caplog.records if r.getMessage() == "request completed")
    assert record.__dict__["path"] == "/health"
    assert record.__dict__["status_code"] == 200


def test_openapi_schema_lists_health(client: TestClient) -> None:
    response = client.get("/openapi.json")

    assert response.status_code == 200
    assert "/health" in response.json()["paths"]


def test_health_reports_degraded_when_the_database_is_unreachable(settings: Settings) -> None:
    broken = settings.model_copy(update={"database_url": "sqlite:////no-such-directory/app.db"})

    with TestClient(create_app(broken)) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "degraded"
    assert response.json()["database"] == "unavailable"
