
"""API tests for Text-to-SQL generation."""

import sqlite3

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.agents import TextToSqlPipeline
from backend.llm.base import StructuredResponse
from backend.schemas.query_spec import QuerySpec
from backend.schemas.sql_generation import SqlGeneration
from backend.schemas.text_to_sql import TextToSqlRequest
from tests.fakes import ScriptedProvider


def use(app: FastAPI, provider: ScriptedProvider) -> TestClient:
    """Swap in a scripted LLM, rebuilding the pipeline that was built with the real one."""
    app.state.llm = provider
    app.state.text_to_sql_pipeline = TextToSqlPipeline(provider, app.state.schema_service)
    return TestClient(app)


def structured_spec(spec: QuerySpec) -> StructuredResponse[QuerySpec]:
    return StructuredResponse(data=spec, provider="scripted", model="test-model")


def structured_sql(sql: SqlGeneration) -> StructuredResponse[SqlGeneration]:
    return StructuredResponse(data=sql, provider="scripted", model="test-model")


def create_sqlite_database() -> bytes:
    """Create a small SQLite database for connection-selection tests."""
    connection = sqlite3.connect(":memory:")
    try:
        connection.execute(
            "CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT NOT NULL)"
        )
        connection.execute(
            "INSERT INTO customers (id, name) VALUES (1, 'Test Customer')"
        )
        return connection.serialize()
    finally:
        connection.close()


def test_generate_returns_the_query_spec_and_the_sql_proposal(seeded_app: FastAPI) -> None:
    spec = QuerySpec(metric="revenue", dimensions=["region"], assumptions=["All time"])
    proposal = SqlGeneration(
        sql="SELECT r.name, SUM(s.revenue) FROM sales s "
        "JOIN orders o ON o.order_id = s.order_id "
        "JOIN customers c ON c.customer_id = o.customer_id "
        "JOIN regions r ON r.region_id = c.region_id GROUP BY r.name",
        assumptions=["Grouped by region name"],
        explanation="Revenue per region.",
    )
    client = use(
        seeded_app,
        ScriptedProvider(
            [structured_spec(spec), structured_sql(proposal)],
            name="gemini",
            model="gemini-2.5-flash",
        ),
    )

    response = client.post("/api/v1/sql/generate", json={"question": "Revenue by region"})

    body = response.json()
    assert response.status_code == 200
    assert body["question"] == "Revenue by region"
    assert body["query_spec"]["metric"] == "revenue"
    assert body["sql"].startswith("SELECT r.name")
    assert body["assumptions"] == ["All time", "Grouped by region name"]
    assert body["explanation"] == "Revenue per region."
    assert body["dialect"] == "sqlite"
    assert (body["provider"], body["model"]) == ("gemini", "gemini-2.5-flash")
    assert body["total_latency_ms"] >= 0


def test_the_endpoint_never_executes_the_proposed_sql(seeded_app: FastAPI) -> None:
    # A destructive statement should still be returned as text, never run.
    spec = QuerySpec(metric="revenue")
    proposal = SqlGeneration(sql="DROP TABLE sales", assumptions=[], explanation="x")
    client = use(seeded_app, ScriptedProvider([structured_spec(spec), structured_sql(proposal)]))

    response = client.post("/api/v1/sql/generate", json={"question": "Anything"})

    assert response.status_code == 200
    assert response.json()["sql"] == "DROP TABLE sales"
    tables = {t["name"] for t in client.get("/api/v1/schema").json()["tables"]}
    assert "sales" in tables  # the table still exists; nothing was executed


def test_generate_uses_the_selected_database_connection(seeded_app: FastAPI) -> None:
    spec = QuerySpec(metric="customer_count")
    proposal = SqlGeneration(
        sql="SELECT COUNT(*) FROM customers",
        assumptions=[],
        explanation="Counts customers in the selected database.",
    )
    client = use(
        seeded_app,
        ScriptedProvider([structured_spec(spec), structured_sql(proposal)]),
    )

    upload_response = client.post(
        "/api/v1/databases/upload",
        data={"name": "Customers database"},
        files={
            "file": (
                "customers.db",
                create_sqlite_database(),
                "application/octet-stream",
            )
        },
    )

    assert upload_response.status_code == 201
    connection_id = upload_response.json()["connection_id"]

    response = client.post(
        "/api/v1/sql/generate",
        json={
            "question": "How many customers are there?",
            "connection_id": connection_id,
        },
    )

    assert response.status_code == 200
    assert response.json()["sql"] == "SELECT COUNT(*) FROM customers"


def test_generate_returns_404_for_an_unknown_connection_id(
    seeded_app: FastAPI,
) -> None:
    client = use(
        seeded_app,
        ScriptedProvider([]),
    )

    response = client.post(
        "/api/v1/sql/generate",
        json={
            "question": "How many customers are there?",
            "connection_id": "unknown-connection-id",
        },
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_an_empty_question_is_rejected(seeded_client: TestClient) -> None:
    response = seeded_client.post("/api/v1/sql/generate", json={"question": "   "})

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "bad_request"


def test_missing_question_is_a_validation_error(seeded_client: TestClient) -> None:
    response = seeded_client.post("/api/v1/sql/generate", json={})

    assert response.status_code == 422


def test_an_unmigrated_database_gives_a_helpful_503(app: FastAPI) -> None:
    client = use(app, ScriptedProvider([]))

    response = client.post("/api/v1/sql/generate", json={"question": "Revenue?"})

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "service_unavailable"


def test_an_llm_failure_is_surfaced_with_the_standard_envelope(seeded_app: FastAPI) -> None:
    from backend.llm.errors import LLMRateLimitError

    client = use(
        seeded_app, ScriptedProvider([LLMRateLimitError("Quota reached.", retry_after=20.0)])
    )

    response = client.post("/api/v1/sql/generate", json={"question": "Revenue?"})

    assert response.status_code == 429
    assert response.json()["error"]["code"] == "llm_rate_limited"


def test_text_to_sql_request_accepts_optional_connection_id() -> None:
    request = TextToSqlRequest(
        question="Revenue by region",
        connection_id="test-connection-123",
    )

    assert request.question == "Revenue by region"
    assert request.connection_id == "test-connection-123"


def test_text_to_sql_request_defaults_connection_id_to_none() -> None:
    request = TextToSqlRequest(question="Revenue by region")

    assert request.connection_id is None
