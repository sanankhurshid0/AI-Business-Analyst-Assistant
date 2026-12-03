"""API tests for the unified error envelope."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.core.exceptions import NotFoundError


def _add_routes(app: FastAPI) -> None:
    def missing() -> None:
        raise NotFoundError("Report 7 does not exist.", details={"report_id": 7})

    def boom() -> None:
        raise RuntimeError("secret internal detail")

    def echo(number: int) -> dict[str, int]:
        return {"number": number}

    app.add_api_route("/_test/missing", missing)
    app.add_api_route("/_test/boom", boom)
    app.add_api_route("/_test/echo/{number}", echo)


def test_unknown_route_returns_structured_404(client: TestClient) -> None:
    response = client.get("/does-not-exist")

    body = response.json()
    assert response.status_code == 404
    assert body["error"]["code"] == "http_error"
    assert body["error"]["message"] == "Not Found"
    assert body["error"]["request_id"] == response.headers["X-Request-ID"]


def test_method_not_allowed_keeps_allow_header(client: TestClient) -> None:
    response = client.post("/health")

    assert response.status_code == 405
    assert "GET" in response.headers["Allow"]
    assert response.json()["error"]["code"] == "http_error"


def test_app_error_is_mapped_to_its_status_and_code(app: FastAPI) -> None:
    _add_routes(app)

    response = TestClient(app).get("/_test/missing")

    body = response.json()
    assert response.status_code == 404
    assert body["error"]["code"] == "not_found"
    assert body["error"]["message"] == "Report 7 does not exist."
    assert body["error"]["details"] == {"report_id": 7}


def test_request_validation_error_lists_problems(app: FastAPI) -> None:
    _add_routes(app)

    response = TestClient(app).get("/_test/echo/not-a-number")

    body = response.json()
    assert response.status_code == 422
    assert body["error"]["code"] == "request_validation_error"
    assert body["error"]["details"][0]["loc"] == ["path", "number"]


def test_unhandled_exception_returns_generic_500_without_leaking(app: FastAPI) -> None:
    _add_routes(app)

    response = TestClient(app, raise_server_exceptions=False).get("/_test/boom")

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert "secret internal detail" not in response.text
    assert response.headers["X-Request-ID"]
