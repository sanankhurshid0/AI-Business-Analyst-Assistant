"""API tests for the Phase 10 ``chart`` field on ``POST /api/v1/analysis/execute``.

Mirrors ``test_analysis_api.py``'s pattern: the real validator, the real
(SQLite) read-only engine, and the real Phase 9/Post-9D analyzers run end to
end, with only the LLM scripted. Covers every analysis kind that can produce
a chart, plus the "unsupported" kind, which must not.
"""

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


def structured_spec(spec: QuerySpec) -> StructuredResponse[QuerySpec]:
    return StructuredResponse(data=spec, provider="scripted", model="test-model")


def structured_sql(sql: SqlGeneration) -> StructuredResponse[SqlGeneration]:
    return StructuredResponse(data=sql, provider="scripted", model="test-model")


# -- kpi -----------------------------------------------------------------------------------


def test_lookup_question_returns_a_number_chart(seeded_app: FastAPI) -> None:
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
            ]
        ),
    )

    response = client.post("/api/v1/analysis/execute", json={"question": "Total revenue?"})
    body = response.json()

    assert response.status_code == 200
    assert body["chart"] is not None
    assert body["chart"]["chart_type"] == "number"
    assert body["chart"]["value"] == body["analysis"]["kpi"]["value"]
    assert body["chart"]["points"] == []


# -- trend -----------------------------------------------------------------------------------


def test_trend_question_returns_a_line_chart(seeded_app: FastAPI) -> None:
    client = use(
        seeded_app,
        ScriptedProvider(
            [
                structured_spec(
                    QuerySpec(metric="revenue", dimensions=["month"], question_type="trend")
                ),
                structured_sql(
                    SqlGeneration(
                        sql=(
                            "SELECT strftime('%Y-%m', o.order_date) AS month, "
                            "SUM(s.revenue) AS revenue FROM sales s "
                            "JOIN orders o ON o.order_id = s.order_id "
                            "GROUP BY month ORDER BY month"
                        ),
                        assumptions=[],
                        explanation="Monthly revenue.",
                    )
                ),
            ]
        ),
    )

    response = client.post("/api/v1/analysis/execute", json={"question": "Monthly revenue trend"})
    body = response.json()

    assert response.status_code == 200
    chart = body["chart"]
    assert chart is not None
    assert chart["chart_type"] == "line"
    assert len(chart["points"]) == len(body["analysis"]["trend"]["points"])
    assert chart["points"][0]["label"] == body["analysis"]["trend"]["points"][0]["period"]
    assert chart["points"][0]["value"] == body["analysis"]["trend"]["points"][0]["value"]


# -- comparison ------------------------------------------------------------------------------


def test_comparison_question_returns_a_two_bar_chart(seeded_app: FastAPI) -> None:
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
                            "JOIN orders o ON o.order_id = s.order_id "
                            "WHERE strftime('%Y-%m', o.order_date) IN ('2026-06', '2026-07') "
                            "GROUP BY period ORDER BY period"
                        ),
                        assumptions=[],
                        explanation="June vs July revenue.",
                    )
                ),
            ]
        ),
    )

    response = client.post(
        "/api/v1/analysis/execute", json={"question": "Compare June and July 2026 revenue"}
    )
    body = response.json()

    assert response.status_code == 200
    chart = body["chart"]
    assert chart is not None
    assert chart["chart_type"] == "bar"
    assert [p["label"] for p in chart["points"]] == ["Baseline", "Comparison"]
    comparison = body["analysis"]["comparison"]
    group = comparison["groups"][0]
    assert chart["points"][0]["value"] == group["baseline_value"]
    assert chart["points"][1]["value"] == group["comparison_value"]


# -- root_cause ------------------------------------------------------------------------------


def test_root_cause_question_returns_a_ranked_bar_chart_when_resolved(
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
    assert body["analysis"]["root_cause"]["resolved"] is True
    chart = body["chart"]
    assert chart is not None
    assert chart["chart_type"] == "bar"
    assert chart["value_format"] == "percent"
    findings = body["analysis"]["root_cause"]["findings"]
    assert len(chart["points"]) == len(findings)
    assert chart["points"][0]["value"] == findings[0]["contribution_pct"]


def test_root_cause_question_returns_no_chart_when_unresolved(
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
    client = use(
        app, ScriptedProvider([structured_spec(primary_spec), structured_sql(primary_sql)])
    )

    response = client.post(
        "/api/v1/analysis/execute", json={"question": "monthly revenue for June and July 2026"}
    )
    body = response.json()

    assert response.status_code == 200
    assert body["analysis"]["root_cause"]["resolved"] is False
    assert body["chart"] is None
    assert body["limitations"]


# -- unsupported -------------------------------------------------------------------------------


def test_unsupported_question_type_returns_no_chart_and_no_duplicate_limitation(
    seeded_app: FastAPI,
) -> None:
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
    assert body["chart"] is None
    # Exactly one limitation: the "no analyzer" one. The chart-unavailable
    # reason for "unsupported" is deliberately not duplicated alongside it.
    assert len(body["limitations"]) == 1
    assert "No deterministic analyzer" in body["limitations"][0]
