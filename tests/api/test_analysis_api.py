"""API tests for POST /api/v1/analysis/execute (Phase 9, Checkpoint 9D).

Mirrors ``test_sql_execute_api.py``'s pattern: the real validator and the real
(SQLite) read-only engine run end to end, with only the LLM scripted.
"""
import sqlite3

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from backend.agents import SqlExecutionPipeline
from backend.analysis import AnalysisService
from backend.config import Settings
from backend.llm.base import StructuredResponse
from backend.main import create_app
from backend.schemas.query_spec import QuerySpec
from backend.schemas.sql_generation import SqlGeneration
from tests.fakes import ScriptedProvider


def use(app: FastAPI, provider: ScriptedProvider, **settings_overrides: object) -> TestClient:
    """Swap in a scripted LLM, rebuilding the pipeline and analysis service built with it."""
    app.state.llm = provider
    settings: Settings = app.state.settings.model_copy(update=settings_overrides)
    app.state.settings = settings
    app.state.sql_execution_pipeline = SqlExecutionPipeline(
        provider,
        app.state.schema_service,
        engine=app.state.read_only_engine,
        max_retries=settings.sql_max_retries,
        row_limit=settings.sql_row_limit,
        timeout_seconds=settings.sql_timeout_seconds,
    )
    app.state.analysis_service = AnalysisService(
        app.state.sql_execution_pipeline, max_root_cause_queries=settings.analysis_max_queries
    )
    return TestClient(app)


def seeded_app_with(settings: Settings, seeded_engine: Engine, **overrides: object) -> FastAPI:
    url = seeded_engine.url.render_as_string(hide_password=False)
    return create_app(settings.model_copy(update={"database_url": url, **overrides}))

def create_uploaded_database() -> bytes:
    """Create a small SQLite database with a table unique to this test."""
    connection = sqlite3.connect(":memory:")
    try:
        connection.execute(
            "CREATE TABLE uploaded_customers "
            "(id INTEGER PRIMARY KEY, name TEXT NOT NULL)"
        )
        connection.execute(
            "INSERT INTO uploaded_customers (id, name) "
            "VALUES (1, 'Test Customer')"
        )
        return connection.serialize()
    finally:
        connection.close()

def structured_spec(spec: QuerySpec) -> StructuredResponse[QuerySpec]:
    return StructuredResponse(data=spec, provider="scripted", model="test-model")


def structured_sql(sql: SqlGeneration) -> StructuredResponse[SqlGeneration]:
    return StructuredResponse(data=sql, provider="scripted", model="test-model")


# -- A successful lookup question, full response-schema shape ---------------------------


def test_execute_runs_a_lookup_question_and_returns_a_kpi(seeded_app: FastAPI) -> None:
    client = use(
        seeded_app,
        ScriptedProvider(
            [
                structured_spec(QuerySpec(metric="revenue", question_type="lookup")),
                structured_sql(
                    SqlGeneration(
                        sql="SELECT SUM(revenue) AS revenue FROM sales",
                        assumptions=[],
                        explanation="Total revenue.",
                    )
                ),
            ],
            name="gemini",
            model="gemini-2.5-flash",
        ),
    )

    response = client.post("/api/v1/analysis/execute", json={"question": "Total revenue?"})

    body = response.json()
    assert response.status_code == 200
    assert body["analysis"]["kind"] == "kpi"
    assert body["analysis"]["kpi"]["operation"] == "sum"
    assert body["analysis"]["kpi"]["value"] > 0
    assert body["query_count"] == 1
    assert len(body["queries"]) == 1
    assert body["queries"][0]["sql"] == "SELECT SUM(revenue) AS revenue FROM sales"
    assert body["max_queries"] == 4  # the default analysis_max_queries
    assert body["limitations"] == []
    assert (body["provider"], body["model"]) == ("gemini", "gemini-2.5-flash")
    assert body["total_latency_ms"] >= 0


# -- A root-cause question, exercising the configured query budget setting --------------


def test_execute_runs_a_root_cause_question_with_the_configured_query_budget(
    settings: Settings, seeded_engine: Engine
) -> None:
    app = seeded_app_with(settings, seeded_engine, analysis_max_queries=4)
    primary_spec = QuerySpec(metric="revenue", dimensions=["month"], question_type="root_cause")
    primary_sql = SqlGeneration(
        sql=(
            "SELECT strftime('%Y-%m', o.order_date) AS month, SUM(s.revenue) AS revenue "
            "FROM sales s JOIN orders o ON o.order_id = s.order_id "
            "WHERE o.order_date >= '2026-06-01' AND o.order_date < '2026-08-01' "
            "GROUP BY month ORDER BY month"
        ),
        assumptions=[],
        explanation="Monthly revenue for June and July 2026.",
    )
    category_spec = QuerySpec(metric="revenue", dimensions=["category", "month"])
    category_sql = SqlGeneration(
        sql=(
            "SELECT c.name AS category, strftime('%Y-%m', o.order_date) AS month, "
            "SUM(s.revenue) AS revenue "
            "FROM sales s JOIN orders o ON o.order_id = s.order_id "
            "JOIN products p ON p.product_id = s.product_id "
            "JOIN categories c ON c.category_id = p.category_id "
            "WHERE o.order_date >= '2026-06-01' AND o.order_date < '2026-08-01' "
            "GROUP BY c.name, month"
        ),
        assumptions=[],
        explanation="Revenue by category and month.",
    )
    client = use(
        app,
        ScriptedProvider(
            [
                structured_spec(primary_spec),
                structured_sql(primary_sql),
                structured_spec(category_spec),
                structured_sql(category_sql),
            ]
        ),
    )

    response = client.post(
        "/api/v1/analysis/execute", json={"question": "monthly revenue for June and July 2026"}
    )

    body = response.json()
    assert response.status_code == 200
    assert body["analysis"]["kind"] == "root_cause"
    assert body["analysis"]["root_cause"]["resolved"] is True
    assert body["max_queries"] == 4
    assert body["query_count"] == 2
    top = body["analysis"]["root_cause"]["findings"][0]
    assert top["key"] == "Electronics"
    # datasets/PATTERNS.md: Electronics explains most of the July drop.
    assert top["contribution_pct"] > 0.4


def test_execute_enforces_a_smaller_configured_query_budget(
    settings: Settings, seeded_engine: Engine
) -> None:
    app = seeded_app_with(settings, seeded_engine, analysis_max_queries=1)
    primary_spec = QuerySpec(
        metric="revenue", dimensions=["category", "month"], question_type="root_cause"
    )
    primary_sql = SqlGeneration(
        sql=(
            "SELECT strftime('%Y-%m', o.order_date) AS month, SUM(s.revenue) AS revenue "
            "FROM sales s JOIN orders o ON o.order_id = s.order_id "
            "WHERE o.order_date >= '2026-06-01' AND o.order_date < '2026-08-01' "
            "GROUP BY month ORDER BY month"
        ),
        assumptions=[],
        explanation="Monthly revenue for June and July 2026.",
    )
    # Only the primary's scripted results: a budget of 1 must mean no
    # follow-up is asked, so ScriptedProvider must never be called again.
    client = use(
        app, ScriptedProvider([structured_spec(primary_spec), structured_sql(primary_sql)])
    )

    response = client.post(
        "/api/v1/analysis/execute", json={"question": "monthly revenue for June and July 2026"}
    )

    body = response.json()
    assert response.status_code == 200
    assert body["max_queries"] == 1
    assert body["query_count"] == 1
    assert body["analysis"]["root_cause"]["resolved"] is False
    assert body["limitations"]


# -- Invalid requests and unsupported analysis inputs ------------------------------------


def test_execute_an_empty_question_is_rejected(seeded_client: TestClient) -> None:
    response = seeded_client.post("/api/v1/analysis/execute", json={"question": "   "})

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "bad_request"


def test_execute_missing_question_is_a_validation_error(seeded_client: TestClient) -> None:
    response = seeded_client.post("/api/v1/analysis/execute", json={})

    assert response.status_code == 422


def test_execute_an_unsupported_question_type_still_returns_200(seeded_app: FastAPI) -> None:
    client = use(
        seeded_app,
        ScriptedProvider(
            [
                structured_spec(QuerySpec(metric="revenue", question_type="other")),
                structured_sql(
                    SqlGeneration(
                        sql="SELECT SUM(revenue) AS revenue FROM sales",
                        assumptions=[],
                        explanation="x",
                    )
                ),
            ]
        ),
    )

    response = client.post("/api/v1/analysis/execute", json={"question": "Tell me about sales"})

    body = response.json()
    assert response.status_code == 200
    assert body["analysis"]["kind"] == "unsupported"
    assert body["limitations"]


# -- Insufficient, truncated, and incompatible data become the standard error envelope ---


def test_execute_reports_insufficient_data_with_the_standard_envelope(seeded_app: FastAPI) -> None:
    client = use(
        seeded_app,
        ScriptedProvider(
            [
                structured_spec(QuerySpec(metric="revenue", question_type="lookup")),
                structured_sql(
                    SqlGeneration(
                        sql="SELECT revenue FROM sales WHERE 1 = 0",
                        assumptions=[],
                        explanation="Deliberately empty.",
                    )
                ),
            ]
        ),
    )

    response = client.post("/api/v1/analysis/execute", json={"question": "Total revenue?"})

    body = response.json()
    assert response.status_code == 400
    assert body["error"]["code"] == "analysis_insufficient_data"


def test_execute_reports_truncation_with_the_standard_envelope(
    settings: Settings, seeded_engine: Engine
) -> None:
    app = seeded_app_with(settings, seeded_engine, sql_row_limit=2)
    client = use(
        app,
        ScriptedProvider(
            [
                structured_spec(QuerySpec(metric="revenue", question_type="lookup")),
                structured_sql(
                    SqlGeneration(
                        sql="SELECT revenue FROM sales",
                        assumptions=[],
                        explanation="Every row.",
                    )
                ),
            ]
        ),
    )

    response = client.post("/api/v1/analysis/execute", json={"question": "Total revenue?"})

    body = response.json()
    assert response.status_code == 400
    assert body["error"]["code"] == "analysis_truncated_result"


def test_execute_reports_an_incompatible_comparison_with_the_standard_envelope(
    seeded_app: FastAPI,
) -> None:
    client = use(
        seeded_app,
        ScriptedProvider(
            [
                structured_spec(QuerySpec(metric="revenue", question_type="comparison")),
                structured_sql(
                    SqlGeneration(
                        sql=(
                            "SELECT strftime('%Y-%m', o.order_date) AS period, "
                            "SUM(s.revenue) AS revenue FROM sales s "
                            "JOIN orders o ON o.order_id = s.order_id GROUP BY period"
                        ),
                        assumptions=[],
                        explanation="Every month, not just two.",
                    )
                ),
            ]
        ),
    )

    response = client.post("/api/v1/analysis/execute", json={"question": "Compare two periods"})

    body = response.json()
    assert response.status_code == 400
    assert body["error"]["code"] == "analysis_incompatible"


# -- SQL/query-runner failures propagate exactly like /api/v1/sql/execute ---------------


def test_execute_surfaces_sql_validation_exhaustion_with_the_standard_envelope(
    seeded_app: FastAPI,
) -> None:
    spec = QuerySpec(metric="revenue", question_type="lookup")
    destructive = SqlGeneration(sql="DROP TABLE sales", assumptions=[], explanation="x")
    client = use(
        seeded_app, ScriptedProvider([structured_spec(spec), *([structured_sql(destructive)] * 4)])
    )

    response = client.post("/api/v1/analysis/execute", json={"question": "Anything"})

    body = response.json()
    assert response.status_code == 400
    assert body["error"]["code"] == "sql_validation_exhausted"
    # The table must still exist: nothing was ever executed.
    tables = {t["name"] for t in client.get("/api/v1/schema").json()["tables"]}
    assert "sales" in tables


def test_execute_on_an_unmigrated_database_gives_a_helpful_503(app: FastAPI) -> None:
    client = use(app, ScriptedProvider([]))

    response = client.post("/api/v1/analysis/execute", json={"question": "Revenue?"})

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "service_unavailable"


# -- /api/v1/sql/* is unaffected: independent pipelines, independent behavior -----------


def test_analysis_and_sql_endpoints_are_backed_by_independent_pipelines(
    seeded_app: FastAPI,
) -> None:
    assert seeded_app.state.analysis_service is not None
    assert seeded_app.state.sql_execution_pipeline is not None


def test_sql_execute_endpoint_is_unaffected_by_the_analysis_endpoint_existing(
    seeded_app: FastAPI,
) -> None:
    spec = QuerySpec(metric="revenue")
    proposal = SqlGeneration(
        sql="SELECT COUNT(*) AS total FROM sales", assumptions=[], explanation="Row count."
    )
    client = use(seeded_app, ScriptedProvider([structured_spec(spec), structured_sql(proposal)]))

    response = client.post("/api/v1/sql/execute", json={"question": "How many sales rows?"})

    body = response.json()
    assert response.status_code == 200
    assert body["result"]["columns"] == ["total"]

def test_execute_uses_the_selected_database_connection(
    seeded_app: FastAPI,
) -> None:
    client = use(
        seeded_app,
        ScriptedProvider(
            [
                structured_spec(
                    QuerySpec(metric="customer_count", question_type="other")
                ),
                structured_sql(
                    SqlGeneration(
                        sql="SELECT COUNT(*) AS total FROM uploaded_customers",
                        assumptions=[],
                        explanation="Counts uploaded customers.",
                    )
                ),
            ]
        ),
    )

    upload_response = client.post(
        "/api/v1/databases/upload",
        data={"name": "Uploaded customers"},
        files={
            "file": (
                "uploaded_customers.db",
                create_uploaded_database(),
                "application/octet-stream",
            )
        },
    )

    assert upload_response.status_code == 201
    connection_id = upload_response.json()["connection_id"]

    response = client.post(
        "/api/v1/analysis/execute",
        json={
            "question": "How many uploaded customers are there?",
            "connection_id": connection_id,
        },
    )

    body = response.json()

    assert response.status_code == 200
    assert body["queries"][0]["sql"] == (
        "SELECT COUNT(*) AS total FROM uploaded_customers"
    )
    assert body["analysis"]["kind"] == "unsupported"


def test_execute_returns_404_for_an_unknown_connection_id(
    seeded_app: FastAPI,
) -> None:
    client = use(seeded_app, ScriptedProvider([]))

    response = client.post(
        "/api/v1/analysis/execute",
        json={
            "question": "How many customers are there?",
            "connection_id": "unknown-connection-id",
        },
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
