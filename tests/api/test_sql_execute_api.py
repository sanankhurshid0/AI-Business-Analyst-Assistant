
"""API tests for POST /api/v1/sql/execute (Phase 8, Checkpoint 8F).

Unlike ``/generate`` (see ``test_sql_api.py``), this endpoint runs the full
Checkpoint 8D validation-with-retry pipeline and then Checkpoint 8E safe
execution, so these tests exercise the real validator and the real (SQLite)
read-only engine — only the LLM is scripted.
"""

import sqlite3

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from backend.agents import SqlExecutionPipeline
from backend.config import Settings
from backend.llm.base import StructuredResponse
from backend.main import create_app
from backend.schemas.query_spec import QuerySpec
from backend.schemas.sql_generation import SqlGeneration
from tests.fakes import ScriptedProvider


def use(app: FastAPI, provider: ScriptedProvider) -> TestClient:
    """Swap in a scripted LLM, rebuilding the pipeline that was built with the real one."""
    app.state.llm = provider
    app.state.sql_execution_pipeline = SqlExecutionPipeline(
        provider,
        app.state.schema_service,
        engine=app.state.read_only_engine,
        max_retries=app.state.settings.sql_max_retries,
        row_limit=app.state.settings.sql_row_limit,
        timeout_seconds=app.state.settings.sql_timeout_seconds,
    )
    return TestClient(app)


def seeded_app_with(settings: Settings, seeded_engine: Engine, **overrides: object) -> FastAPI:
    """A seeded app built with one or more settings overridden (e.g. a small row limit)."""
    url = seeded_engine.url.render_as_string(hide_password=False)
    return create_app(settings.model_copy(update={"database_url": url, **overrides}))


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


def structured_spec(spec: QuerySpec) -> StructuredResponse[QuerySpec]:
    return StructuredResponse(data=spec, provider="scripted", model="test-model")


def structured_sql(sql: SqlGeneration) -> StructuredResponse[SqlGeneration]:
    return StructuredResponse(data=sql, provider="scripted", model="test-model")


# -- A valid proposal is validated and actually run -----------------------------------


def test_execute_validates_and_runs_the_sql_returning_real_rows(seeded_app: FastAPI) -> None:
    spec = QuerySpec(metric="revenue")
    proposal = SqlGeneration(
        sql="SELECT COUNT(*) AS total FROM sales", assumptions=[], explanation="Row count."
    )
    client = use(
        seeded_app,
        ScriptedProvider(
            [structured_spec(spec), structured_sql(proposal)],
            name="gemini",
            model="gemini-2.5-flash",
        ),
    )

    response = client.post("/api/v1/sql/execute", json={"question": "How many sales rows?"})

    body = response.json()
    assert response.status_code == 200
    assert body["sql"] == proposal.sql
    assert body["attempts"] == 1
    assert body["retries"] == []
    assert body["result"]["columns"] == ["total"]
    assert body["result"]["row_count"] == 1
    assert int(body["result"]["rows"][0]["total"]) > 0  # the real, seeded sales table
    assert body["result"]["truncated"] is False
    assert (body["provider"], body["model"]) == ("gemini", "gemini-2.5-flash")
    for field in ("intent_latency_ms", "validation_latency_ms", "execution_latency_ms"):
        assert body[field] >= 0
    assert body["total_latency_ms"] >= (
        body["intent_latency_ms"]
        + body["validation_latency_ms"]
        + body["execution_latency_ms"]
        - 0.5
    )


# -- Selected database connection -----------------------------------------------------


def test_execute_uses_the_selected_database_connection(seeded_app: FastAPI) -> None:
    spec = QuerySpec(metric="customer_count")
    proposal = SqlGeneration(
        sql="SELECT COUNT(*) AS total FROM customers",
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
        "/api/v1/sql/execute",
        json={
            "question": "How many customers are there?",
            "connection_id": connection_id,
        },
    )

    body = response.json()
    assert response.status_code == 200
    assert body["sql"] == proposal.sql
    assert body["result"]["columns"] == ["total"]
    assert body["result"]["row_count"] == 1
    assert body["result"]["rows"][0]["total"] == 1
    assert body["result"]["truncated"] is False


def test_execute_returns_404_for_an_unknown_connection_id(seeded_app: FastAPI) -> None:
    client = use(seeded_app, ScriptedProvider([]))

    response = client.post(
        "/api/v1/sql/execute",
        json={
            "question": "How many customers are there?",
            "connection_id": "unknown-connection-id",
        },
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


# -- Retry: a rejected proposal is retried, not executed -------------------------------


def test_execute_retries_an_invalid_proposal_then_runs_the_corrected_one(
    seeded_app: FastAPI,
) -> None:
    spec = QuerySpec(metric="revenue")
    bad = SqlGeneration(sql="SELECT revenue FROM saless", assumptions=[], explanation="x")
    good = SqlGeneration(
        sql="SELECT SUM(revenue) AS total FROM sales", assumptions=[], explanation="x"
    )
    client = use(
        seeded_app,
        ScriptedProvider([structured_spec(spec), structured_sql(bad), structured_sql(good)]),
    )

    response = client.post("/api/v1/sql/execute", json={"question": "Total revenue"})

    body = response.json()
    assert response.status_code == 200
    assert body["sql"] == good.sql
    assert body["attempts"] == 2
    assert len(body["retries"]) == 1
    assert body["retries"][0]["sql"] == bad.sql
    assert body["retries"][0]["error_code"] == "sql_unknown_table"
    assert body["result"]["rows"][0]["total"] is not None


# -- A proposal that never validates is never executed ----------------------------------


def test_execute_never_runs_sql_that_fails_validation(seeded_app: FastAPI) -> None:
    spec = QuerySpec(metric="revenue")
    destructive = SqlGeneration(sql="DROP TABLE sales", assumptions=[], explanation="x")
    # 1 initial attempt + 3 default retries = 4 generation calls, all rejected the same way.
    client = use(
        seeded_app,
        ScriptedProvider([structured_spec(spec), *([structured_sql(destructive)] * 4)]),
    )

    response = client.post("/api/v1/sql/execute", json={"question": "Anything"})

    body = response.json()
    assert response.status_code == 400
    assert body["error"]["code"] == "sql_validation_exhausted"
    assert len(body["error"]["details"]["attempts"]) == 4
    assert all(a["sql"] == destructive.sql for a in body["error"]["details"]["attempts"])
    # The table must still exist: nothing was ever executed.
    tables = {t["name"] for t in client.get("/api/v1/schema").json()["tables"]}
    assert "sales" in tables


# -- Row limit and truncation are enforced end-to-end -----------------------------------


def test_execute_reports_truncation_when_the_row_limit_is_small(
    settings: Settings, seeded_engine: Engine
) -> None:
    app = seeded_app_with(settings, seeded_engine, sql_row_limit=2)
    spec = QuerySpec(metric="revenue")
    proposal = SqlGeneration(
        sql="SELECT sale_id FROM sales ORDER BY sale_id", assumptions=[], explanation="x"
    )
    client = use(app, ScriptedProvider([structured_spec(spec), structured_sql(proposal)]))

    response = client.post("/api/v1/sql/execute", json={"question": "All sale ids"})

    body = response.json()
    assert response.status_code == 200
    assert body["result"]["row_count"] == 2
    assert body["result"]["truncated"] is True


# -- Standard request/error-envelope behavior, same conventions as /generate ------------


def test_execute_an_empty_question_is_rejected(seeded_client: TestClient) -> None:
    response = seeded_client.post("/api/v1/sql/execute", json={"question": "   "})

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "bad_request"


def test_execute_missing_question_is_a_validation_error(seeded_client: TestClient) -> None:
    response = seeded_client.post("/api/v1/sql/execute", json={})

    assert response.status_code == 422


def test_execute_on_an_unmigrated_database_gives_a_helpful_503(app: FastAPI) -> None:
    client = use(app, ScriptedProvider([]))

    response = client.post("/api/v1/sql/execute", json={"question": "Revenue?"})

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "service_unavailable"


def test_execute_surfaces_an_llm_failure_with_the_standard_envelope(seeded_app: FastAPI) -> None:
    from backend.llm.errors import LLMRateLimitError

    client = use(
        seeded_app, ScriptedProvider([LLMRateLimitError("Quota reached.", retry_after=20.0)])
    )

    response = client.post("/api/v1/sql/execute", json={"question": "Revenue?"})

    assert response.status_code == 429
    assert response.json()["error"]["code"] == "llm_rate_limited"


# -- The two endpoints are independent -----------------------------------------------


def test_generate_and_execute_are_backed_by_independent_pipelines(seeded_app: FastAPI) -> None:
    assert seeded_app.state.text_to_sql_pipeline is not seeded_app.state.sql_execution_pipeline
    assert seeded_app.state.read_only_engine is not seeded_app.state.engine
