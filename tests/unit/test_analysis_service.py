"""Tests for ``AnalysisService`` (Phase 9, Checkpoint 9D).

Every test here wires a real ``SqlExecutionPipeline`` against the real seeded
database (only the LLM is scripted, via ``ScriptedProvider``), exactly like
``test_sql_execute_api.py`` and the Checkpoint 9C integration test in
``test_root_cause_analyzer.py`` — so these tests exercise the real intent
extraction -> validation -> safe execution chain, with the Phase 9A-9C
analyzers (unmodified) computing over the real rows that chain returns.
"""

import pytest
from sqlalchemy import Engine

from backend.agents import SqlExecutionPipeline
from backend.analysis.errors import (
    AnalysisIncompatibleError,
    AnalysisInsufficientDataError,
    AnalysisTruncatedResultError,
)
from backend.analysis.service import AnalysisService
from backend.llm.base import StructuredResponse
from backend.repositories.schema_repository import SchemaRepository
from backend.repositories.table_repository import TableRepository
from backend.schemas.query_spec import QuerySpec
from backend.schemas.sql_generation import SqlGeneration
from backend.services.schema_service import SchemaService
from backend.sql_safety.errors import SqlValidationExhaustedError
from backend.sql_safety.read_only_engine import create_read_only_engine
from tests.fakes import ScriptedProvider


def _url(engine: Engine) -> str:
    return engine.url.render_as_string(hide_password=False)


def structured_spec(spec: QuerySpec) -> StructuredResponse[QuerySpec]:
    return StructuredResponse(data=spec, provider="scripted", model="test-model")


def structured_sql(sql: SqlGeneration) -> StructuredResponse[SqlGeneration]:
    return StructuredResponse(data=sql, provider="scripted", model="test-model")


def _service(
    seeded_engine: Engine,
    provider: ScriptedProvider,
    *,
    max_root_cause_queries: int = 4,
    row_limit: int = 1000,
) -> AnalysisService:
    schema_service = SchemaService(SchemaRepository(seeded_engine), TableRepository(seeded_engine))
    pipeline = SqlExecutionPipeline(
        provider,
        schema_service,
        engine=create_read_only_engine(_url(seeded_engine)),
        max_retries=3,
        row_limit=row_limit,
        timeout_seconds=30.0,
    )
    return AnalysisService(pipeline, max_root_cause_queries=max_root_cause_queries)


# -- Successful requests, one per question_type -----------------------------------------


async def test_lookup_question_computes_a_kpi(seeded_engine: Engine) -> None:
    provider = ScriptedProvider(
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
    )
    service = _service(seeded_engine, provider)

    response = await service.run("What is total revenue?")

    assert response.analysis.kind == "kpi"
    assert response.analysis.kpi is not None
    assert response.analysis.kpi.operation == "sum"
    assert response.analysis.kpi.value > 0
    assert response.query_count == 1
    assert len(response.queries) == 1
    assert response.queries[0].purpose == "primary"
    assert response.max_queries == 4
    assert response.limitations == []


async def test_trend_question_computes_a_trend_and_outliers(seeded_engine: Engine) -> None:
    provider = ScriptedProvider(
        [
            structured_spec(
                QuerySpec(metric="revenue", dimensions=["month"], question_type="trend")
            ),
            structured_sql(
                SqlGeneration(
                    sql=(
                        "SELECT strftime('%Y-%m', o.order_date) AS month, "
                        "SUM(s.revenue) AS revenue "
                        "FROM sales s JOIN orders o ON o.order_id = s.order_id "
                        "GROUP BY month ORDER BY month"
                    ),
                    assumptions=[],
                    explanation="Monthly revenue.",
                )
            ),
        ]
    )
    service = _service(seeded_engine, provider)

    response = await service.run("How has monthly revenue trended?")

    assert response.analysis.kind == "trend"
    assert response.analysis.trend is not None
    assert len(response.analysis.trend.points) > 1
    # datasets/PATTERNS.md pattern 1: July 2026 is a real decline from June.
    assert response.analysis.trend.overall_change_abs is not None


async def test_comparison_question_compares_two_periods(seeded_engine: Engine) -> None:
    provider = ScriptedProvider(
        [
            structured_spec(QuerySpec(metric="revenue", question_type="comparison")),
            structured_sql(
                SqlGeneration(
                    sql=(
                        "SELECT strftime('%Y-%m', o.order_date) AS period, "
                        "SUM(s.revenue) AS revenue "
                        "FROM sales s JOIN orders o ON o.order_id = s.order_id "
                        "WHERE strftime('%Y-%m', o.order_date) IN ('2026-06', '2026-07') "
                        "GROUP BY period ORDER BY period"
                    ),
                    assumptions=[],
                    explanation="June vs July revenue.",
                )
            ),
        ]
    )
    service = _service(seeded_engine, provider)

    response = await service.run("Compare June and July 2026 revenue")

    assert response.analysis.kind == "comparison"
    assert response.analysis.comparison is not None
    # datasets/PATTERNS.md pattern 1: July is a real decline from June.
    assert response.analysis.comparison.total_change_abs < 0


async def test_root_cause_question_reuses_the_primary_query_without_a_second_llm_call(
    seeded_engine: Engine,
) -> None:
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
    # Exactly 4 scripted results: one spec+sql pair for the primary query, one
    # for the single category breakdown. If AnalysisService asked the LLM a
    # second time for the primary question (instead of reusing the response
    # it already had), this list would be exhausted early and the test would
    # fail with an IndexError from ScriptedProvider, not a clean assertion.
    provider = ScriptedProvider(
        [
            structured_spec(primary_spec),
            structured_sql(primary_sql),
            structured_spec(category_spec),
            structured_sql(category_sql),
        ]
    )
    service = _service(seeded_engine, provider)

    response = await service.run("monthly revenue for June and July 2026")

    assert provider.calls == 4  # 2 intent + 2 sql-generation calls, never more
    assert response.analysis.kind == "root_cause"
    assert response.analysis.root_cause is not None
    assert response.analysis.root_cause.resolved is True
    assert len(response.queries) == 2
    assert response.queries[0].purpose == "primary"
    assert response.queries[0].sql == primary_sql.sql
    assert response.queries[1].purpose == "root-cause follow-up"
    assert response.queries[1].sql == category_sql.sql
    top = response.analysis.root_cause.findings[0]
    assert top.key == "Electronics"
    # datasets/PATTERNS.md: Electronics explains most of the July drop.
    assert top.contribution_pct > 0.4


async def test_unsupported_question_type_returns_200_with_a_limitation(
    seeded_engine: Engine,
) -> None:
    provider = ScriptedProvider(
        [
            structured_spec(QuerySpec(metric="revenue", question_type="ranking")),
            structured_sql(
                SqlGeneration(
                    sql=(
                        "SELECT o.customer_id, SUM(s.revenue) AS revenue FROM sales s "
                        "JOIN orders o ON o.order_id = s.order_id GROUP BY o.customer_id"
                    ),
                    assumptions=[],
                    explanation="Revenue by customer.",
                )
            ),
        ]
    )
    service = _service(seeded_engine, provider)

    response = await service.run("Which customers generate the most revenue?")

    assert response.analysis.kind == "unsupported"
    assert response.analysis.kpi is None
    assert len(response.queries) == 1  # the executed query's rows are still returned
    assert any("ranking" in limitation for limitation in response.limitations)


# -- Insufficient, truncated, and incompatible data propagate as typed errors -----------


async def test_insufficient_data_propagates_unchanged(seeded_engine: Engine) -> None:
    provider = ScriptedProvider(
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
    )
    service = _service(seeded_engine, provider)

    with pytest.raises(AnalysisInsufficientDataError):
        await service.run("What is total revenue?")


async def test_truncated_result_propagates_unchanged(seeded_engine: Engine) -> None:
    provider = ScriptedProvider(
        [
            structured_spec(QuerySpec(metric="revenue", question_type="lookup")),
            structured_sql(
                SqlGeneration(
                    sql="SELECT revenue FROM sales",
                    assumptions=[],
                    explanation="Every sale row.",
                )
            ),
        ]
    )
    service = _service(seeded_engine, provider, row_limit=2)

    with pytest.raises(AnalysisTruncatedResultError, match="truncated"):
        await service.run("What is total revenue?")


async def test_comparison_with_the_wrong_row_count_is_incompatible(seeded_engine: Engine) -> None:
    provider = ScriptedProvider(
        [
            structured_spec(QuerySpec(metric="revenue", question_type="comparison")),
            structured_sql(
                SqlGeneration(
                    sql=(
                        "SELECT strftime('%Y-%m', o.order_date) AS period, "
                        "SUM(s.revenue) AS revenue "
                        "FROM sales s JOIN orders o ON o.order_id = s.order_id GROUP BY period"
                    ),
                    assumptions=[],
                    explanation="Every month, not just two.",
                )
            ),
        ]
    )
    service = _service(seeded_engine, provider)

    with pytest.raises(AnalysisIncompatibleError, match="exactly 2 rows"):
        await service.run("Compare two periods")


# -- SQL/query-runner failures propagate exactly like /api/v1/sql/execute ---------------


async def test_sql_validation_failure_propagates_unchanged(seeded_engine: Engine) -> None:
    spec = QuerySpec(metric="revenue", question_type="lookup")
    destructive = SqlGeneration(sql="DROP TABLE sales", assumptions=[], explanation="x")
    # 1 initial attempt + 3 default retries = 4 generation calls, all rejected.
    provider = ScriptedProvider([structured_spec(spec), *([structured_sql(destructive)] * 4)])
    service = _service(seeded_engine, provider)

    with pytest.raises(SqlValidationExhaustedError):
        await service.run("Anything")


# -- The configured root-cause query budget is actually enforced ------------------------


async def test_root_cause_query_budget_of_one_means_no_follow_up_is_ever_asked(
    seeded_engine: Engine,
) -> None:
    primary_spec = QuerySpec(
        metric="revenue", dimensions=["category", "region"], question_type="root_cause"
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
    # Only enough scripted results for the primary query. If the service
    # exceeded a budget of 1 and asked a follow-up anyway, ScriptedProvider
    # would raise IndexError on the next generate_structured() call instead
    # of the response ever being returned.
    provider = ScriptedProvider([structured_spec(primary_spec), structured_sql(primary_sql)])
    service = _service(seeded_engine, provider, max_root_cause_queries=1)

    response = await service.run("monthly revenue for June and July 2026")

    assert response.max_queries == 1
    assert response.query_count == 1
    assert len(response.queries) == 1
    assert response.analysis.root_cause is not None
    assert response.analysis.root_cause.resolved is False
    assert response.limitations  # RootCauseResult's own limitation is surfaced


async def test_root_cause_does_not_repeat_a_duplicated_candidate_dimension(
    seeded_engine: Engine,
) -> None:
    primary_spec = QuerySpec(
        # The same dimension named twice: the SQL generator could plausibly be
        # asked for it twice if RootCauseAnalyzer didn't deduplicate.
        metric="revenue",
        dimensions=["category", "category"],
        question_type="root_cause",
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
    # Only one breakdown's worth of scripted results: if the duplicated
    # "category" entry in candidate_dimensions caused a second, identical
    # follow-up query, the provider would run out and raise IndexError.
    provider = ScriptedProvider(
        [
            structured_spec(primary_spec),
            structured_sql(primary_sql),
            structured_spec(category_spec),
            structured_sql(category_sql),
        ]
    )
    service = _service(seeded_engine, provider, max_root_cause_queries=4)

    response = await service.run("monthly revenue for June and July 2026")

    assert len(response.queries) == 2  # primary + exactly one category breakdown
    assert response.analysis.root_cause is not None
    assert len(response.analysis.root_cause.queries) == 2


# =========================================================================
# Post-9D correctness fixes (audit findings)
# =========================================================================

# -- Priority 1: comparison row ordering must never depend on SQL row order -------------

_JUNE_JULY_EXPECTED_CHANGE = -82090.73999999999  # independently computed via raw SQL


async def test_comparison_ascending_row_order_matches_independent_calc(
    seeded_engine: Engine,
) -> None:
    provider = ScriptedProvider(
        [
            structured_spec(QuerySpec(metric="revenue", question_type="comparison")),
            structured_sql(
                SqlGeneration(
                    sql=(
                        "SELECT strftime('%Y-%m', o.order_date) AS period, "
                        "SUM(s.revenue) AS revenue FROM sales s "
                        "JOIN orders o ON o.order_id = s.order_id "
                        "WHERE strftime('%Y-%m', o.order_date) IN ('2026-06', '2026-07') "
                        "GROUP BY period ORDER BY period ASC"  # June row first, July second
                    ),
                    assumptions=[],
                    explanation="June vs July revenue, ascending.",
                )
            ),
        ]
    )
    service = _service(seeded_engine, provider)

    response = await service.run("Compare June and July 2026 revenue")

    assert response.analysis.comparison is not None
    assert response.analysis.comparison.total_change_abs == pytest.approx(
        _JUNE_JULY_EXPECTED_CHANGE
    )


async def test_comparison_descending_row_order_still_matches_independent_calc(
    seeded_engine: Engine,
) -> None:
    """Reproduces the audit's exact bug: SQL ordered DESC used to invert the sign."""
    provider = ScriptedProvider(
        [
            structured_spec(QuerySpec(metric="revenue", question_type="comparison")),
            structured_sql(
                SqlGeneration(
                    sql=(
                        "SELECT strftime('%Y-%m', o.order_date) AS period, "
                        "SUM(s.revenue) AS revenue FROM sales s "
                        "JOIN orders o ON o.order_id = s.order_id "
                        "WHERE strftime('%Y-%m', o.order_date) IN ('2026-06', '2026-07') "
                        "GROUP BY period ORDER BY period DESC"  # July row first, June second
                    ),
                    assumptions=[],
                    explanation="June vs July revenue, descending (July row comes first).",
                )
            ),
        ]
    )
    service = _service(seeded_engine, provider)

    response = await service.run("Compare June and July 2026 revenue")

    assert response.analysis.comparison is not None
    # Before the fix this was reported as +82090.74 (wrong sign).
    assert response.analysis.comparison.total_change_abs == pytest.approx(
        _JUNE_JULY_EXPECTED_CHANGE
    )


async def test_comparison_reversed_raw_row_order_with_no_order_by_still_matches(
    seeded_engine: Engine,
) -> None:
    """Rows built from literal, hand-ordered branches (July first), no ORDER BY at all.

    Bare ``UNION`` is not usable here: it parses to a separate ``sqlglot`` AST
    node (``exp.Union``) that Checkpoint 8A's single-``SELECT`` allow-list
    already rejects. A ``VALUES``-derived table doesn't work either: SQLite's
    auto-named ``column1``/``column2`` columns aren't resolvable against the
    real schema, so Checkpoint 8B's schema validator rejects them. A
    ``WITH ... AS (SELECT ... UNION ALL SELECT ...) SELECT ... FROM cte``
    construct satisfies both: its outer node is still a single ``exp.Select``
    (passes 8A), and its own named, aliased columns are resolvable by 8B's
    schema qualifier.
    """
    provider = ScriptedProvider(
        [
            structured_spec(QuerySpec(metric="revenue", question_type="comparison")),
            structured_sql(
                SqlGeneration(
                    sql=(
                        "WITH two_periods AS ("
                        "SELECT '2026-07' AS period, "
                        "(SELECT SUM(s.revenue) FROM sales s JOIN orders o "
                        "ON o.order_id = s.order_id "
                        "WHERE strftime('%Y-%m', o.order_date) = '2026-07') AS revenue "
                        "UNION ALL "
                        "SELECT '2026-06' AS period, "
                        "(SELECT SUM(s.revenue) FROM sales s JOIN orders o "
                        "ON o.order_id = s.order_id "
                        "WHERE strftime('%Y-%m', o.order_date) = '2026-06') AS revenue"
                        ") SELECT period, revenue FROM two_periods"
                    ),
                    assumptions=[],
                    explanation="July branch first, no ORDER BY at all.",
                )
            ),
        ]
    )
    service = _service(seeded_engine, provider)

    response = await service.run("Compare June and July 2026 revenue")

    assert response.analysis.comparison is not None
    assert response.analysis.comparison.total_change_abs == pytest.approx(
        _JUNE_JULY_EXPECTED_CHANGE
    )


async def test_comparison_rejects_unparseable_period_labels(seeded_engine: Engine) -> None:
    provider = ScriptedProvider(
        [
            structured_spec(QuerySpec(metric="revenue", question_type="comparison")),
            structured_sql(
                SqlGeneration(
                    sql=(
                        "WITH two_periods AS ("
                        "SELECT 'Q2 2026' AS period, 100.0 AS revenue "
                        "UNION ALL "
                        "SELECT 'Q3 2026' AS period, 90.0 AS revenue"
                        ") SELECT period, revenue FROM two_periods"
                    ),
                    assumptions=[],
                    explanation="Quarter labels - not a format _parse_period understands.",
                )
            ),
        ]
    )
    service = _service(seeded_engine, provider)

    with pytest.raises(AnalysisIncompatibleError, match="parse"):
        await service.run("Compare Q2 and Q3 2026 revenue")


async def test_comparison_rejects_missing_period_column(seeded_engine: Engine) -> None:
    """Only the metric column is present - no period/date column to order by at all."""
    provider = ScriptedProvider(
        [
            structured_spec(QuerySpec(metric="revenue", question_type="comparison")),
            structured_sql(
                SqlGeneration(
                    sql=(
                        "WITH two_rows AS (SELECT 100.0 AS revenue UNION ALL "
                        "SELECT 90.0 AS revenue) SELECT revenue FROM two_rows"
                    ),
                    assumptions=[],
                    explanation="Two revenue values, no period column at all.",
                )
            ),
        ]
    )
    service = _service(seeded_engine, provider)

    with pytest.raises(AnalysisIncompatibleError, match="period column"):
        await service.run("Compare two periods")


async def test_comparison_rejects_two_rows_with_the_same_parsed_period(
    seeded_engine: Engine,
) -> None:
    """Two differently-formatted labels that parse to the identical date are not distinct."""
    provider = ScriptedProvider(
        [
            structured_spec(QuerySpec(metric="revenue", question_type="comparison")),
            structured_sql(
                SqlGeneration(
                    sql=(
                        "WITH two_periods AS ("
                        "SELECT '2026-06' AS period, 100.0 AS revenue "
                        "UNION ALL "
                        "SELECT '2026-06-01' AS period, 90.0 AS revenue"
                        ") SELECT period, revenue FROM two_periods"
                    ),
                    assumptions=[],
                    explanation="Same month, two different-looking but equivalent labels.",
                )
            ),
        ]
    )
    service = _service(seeded_engine, provider)

    with pytest.raises(AnalysisIncompatibleError, match="distinct periods"):
        await service.run("Compare two periods")


# -- Priority 2: metric-column inference must never guess the last column ---------------


async def test_metric_inference_follows_sql_alias_to_total_sales_amount(
    seeded_engine: Engine,
) -> None:
    """Reproduces the audit's exact repro: alias 'total_sales_amount' plus an unrelated 'n'."""
    provider = ScriptedProvider(
        [
            structured_spec(
                QuerySpec(metric="revenue", dimensions=["month"], question_type="trend")
            ),
            structured_sql(
                SqlGeneration(
                    sql=(
                        "SELECT strftime('%Y-%m', o.order_date) AS month, "
                        "SUM(s.revenue) AS total_sales_amount, COUNT(*) AS n "
                        "FROM sales s JOIN orders o ON o.order_id = s.order_id "
                        "GROUP BY month ORDER BY month"
                    ),
                    assumptions=[],
                    explanation="Monthly revenue, aliased oddly, plus an unrelated count column.",
                )
            ),
        ]
    )
    service = _service(seeded_engine, provider)

    response = await service.run("Monthly revenue trend")

    assert response.analysis.trend is not None
    # Before the fix, this silently picked 'n' (the COUNT) as the value column.
    assert response.analysis.trend.value_column == "total_sales_amount"
    with_data = next(p for p in response.analysis.trend.points if p.period == "2026-06")
    assert with_data.value == pytest.approx(338975.67)  # matches scenario 2's independent calc


async def test_metric_inference_ambiguous_multiple_columns_reference_the_metric(
    seeded_engine: Engine,
) -> None:
    """Two columns both derived from 'revenue': neither name matches, elimination can't help."""
    provider = ScriptedProvider(
        [
            structured_spec(QuerySpec(metric="revenue", question_type="lookup")),
            structured_sql(
                SqlGeneration(
                    sql="SELECT SUM(revenue) AS total, AVG(revenue) AS average FROM sales",
                    assumptions=[],
                    explanation="Two different aggregates of revenue, neither aliased 'revenue'.",
                )
            ),
        ]
    )
    service = _service(seeded_engine, provider)

    with pytest.raises(AnalysisIncompatibleError, match="unambiguously"):
        await service.run("Total revenue?")


async def test_metric_inference_missing_metric_column_is_rejected(seeded_engine: Engine) -> None:
    """Two columns, neither one 'revenue' and no declared dimension to eliminate either."""
    provider = ScriptedProvider(
        [
            structured_spec(QuerySpec(metric="revenue", question_type="lookup")),
            structured_sql(
                SqlGeneration(
                    sql=(
                        "SELECT customer_id, COUNT(*) AS order_count "
                        "FROM orders GROUP BY customer_id"
                    ),
                    assumptions=[],
                    explanation="Doesn't reference revenue at all.",
                )
            ),
        ]
    )
    service = _service(seeded_engine, provider)

    with pytest.raises(AnalysisIncompatibleError, match="unambiguously"):
        await service.run("Total revenue?")


async def test_metric_inference_exact_name_match_still_works(seeded_engine: Engine) -> None:
    """The common case (SQL aliases the aggregate with the metric's own name) is unaffected."""
    provider = ScriptedProvider(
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
    )
    service = _service(seeded_engine, provider)

    response = await service.run("Total revenue?")

    assert response.analysis.kpi is not None
    assert response.analysis.kpi.value == pytest.approx(6065800.28)


# -- Priority 3: KpiResult.operation must reflect the SQL's real aggregate --------------


async def test_kpi_operation_sum_is_reported_correctly(seeded_engine: Engine) -> None:
    provider = ScriptedProvider(
        [
            structured_spec(QuerySpec(metric="revenue", question_type="lookup")),
            structured_sql(
                SqlGeneration(
                    sql="SELECT SUM(revenue) AS revenue FROM sales", assumptions=[], explanation="x"
                )
            ),
        ]
    )
    service = _service(seeded_engine, provider)

    response = await service.run("Total revenue?")

    assert response.analysis.kpi is not None
    assert response.analysis.kpi.operation == "sum"
    assert response.analysis.kpi.value == pytest.approx(6065800.28)
    assert response.limitations == []


async def test_kpi_operation_avg_is_detected_not_mislabeled_sum(seeded_engine: Engine) -> None:
    provider = ScriptedProvider(
        [
            structured_spec(QuerySpec(metric="revenue", question_type="lookup")),
            structured_sql(
                SqlGeneration(
                    sql="SELECT AVG(revenue) AS revenue FROM sales",
                    assumptions=[],
                    explanation="Average sale revenue.",
                )
            ),
        ]
    )
    service = _service(seeded_engine, provider)

    response = await service.run("What is the average sale revenue?")

    assert response.analysis.kpi is not None
    # Before the fix this was reported as operation="sum".
    assert response.analysis.kpi.operation == "avg"
    assert response.analysis.kpi.value == pytest.approx(221.4927437376762)
    assert response.limitations == []


async def test_kpi_operation_count_is_detected_and_value_is_the_real_count(
    seeded_engine: Engine,
) -> None:
    """The strictest case: COUNT must not be re-counted down to 1 by the single-row shortcut."""
    provider = ScriptedProvider(
        [
            structured_spec(QuerySpec(metric="orders", question_type="lookup")),
            structured_sql(
                SqlGeneration(
                    sql="SELECT COUNT(*) AS orders FROM sales",
                    assumptions=[],
                    explanation="Total number of sale line items.",
                )
            ),
        ]
    )
    service = _service(seeded_engine, provider)

    response = await service.run("How many sales are there?")

    assert response.analysis.kpi is not None
    assert response.analysis.kpi.operation == "count"
    # If the fix instead called KpiCalculator.aggregate(operation="count"), it
    # would count 1 non-null row and wrongly report 1.0, not the real count.
    assert response.analysis.kpi.value == pytest.approx(27386.0)


async def test_kpi_operation_min_is_detected_not_mislabeled_sum(seeded_engine: Engine) -> None:
    provider = ScriptedProvider(
        [
            structured_spec(QuerySpec(metric="revenue", question_type="lookup")),
            structured_sql(
                SqlGeneration(
                    sql="SELECT MIN(revenue) AS revenue FROM sales",
                    assumptions=[],
                    explanation="Smallest single-sale revenue.",
                )
            ),
        ]
    )
    service = _service(seeded_engine, provider)

    response = await service.run("What is the smallest sale?")

    assert response.analysis.kpi is not None
    assert response.analysis.kpi.operation == "min"
    assert response.analysis.kpi.value == pytest.approx(3.8)


async def test_kpi_operation_max_is_detected_not_mislabeled_sum(seeded_engine: Engine) -> None:
    provider = ScriptedProvider(
        [
            structured_spec(QuerySpec(metric="revenue", question_type="lookup")),
            structured_sql(
                SqlGeneration(
                    sql="SELECT MAX(revenue) AS revenue FROM sales",
                    assumptions=[],
                    explanation="Largest single-sale revenue.",
                )
            ),
        ]
    )
    service = _service(seeded_engine, provider)

    response = await service.run("What is the largest sale?")

    assert response.analysis.kpi is not None
    assert response.analysis.kpi.operation == "max"
    assert response.analysis.kpi.value == pytest.approx(3447.0)


async def test_kpi_operation_ambiguous_ratio_reports_a_limitation_not_a_mislabel(
    seeded_engine: Engine,
) -> None:
    """A ratio expression can't be mapped to sum/avg/count/min/max - must not mislabel it."""
    provider = ScriptedProvider(
        [
            structured_spec(QuerySpec(metric="margin", question_type="lookup")),
            structured_sql(
                SqlGeneration(
                    sql="SELECT SUM(revenue - cost) * 1.0 / SUM(revenue) AS margin FROM sales",
                    assumptions=[],
                    explanation="Overall profit margin.",
                )
            ),
        ]
    )
    service = _service(seeded_engine, provider)

    response = await service.run("What is our overall profit margin?")

    assert response.analysis.kpi is not None
    # The value is still correct (summing a single pre-computed value is a
    # no-op), but the operation can't be confidently labeled sum/avg/etc., so
    # it falls back to the safe "sum" label *and* says so explicitly.
    assert response.analysis.kpi.value == pytest.approx(0.21035944823425676)
    assert response.analysis.kpi.operation == "sum"
    assert any(
        "could not reliably confirm" in limitation.lower() for limitation in response.limitations
    )


async def test_multi_kpi_question_computes_multiple_kpis(seeded_engine: Engine) -> None:
    provider = ScriptedProvider(
        [
            structured_spec(
                QuerySpec(
                    metric="revenue",
                    metrics=["revenue", "profit", "profit_margin"],
                    question_type="lookup",
                )
            ),
            structured_sql(
                SqlGeneration(
                    sql=(
                        "SELECT "
                        "SUM(revenue) AS total_revenue, "
                        "SUM(profit) AS total_profit, "
                        "SUM(profit) / SUM(revenue) AS profit_margin "
                        "FROM sales"
                    ),
                    assumptions=[],
                    explanation="Total revenue, total profit, and profit margin.",
                )
            ),
        ]
    )
    service = _service(seeded_engine, provider)

    response = await service.run(
        "What is our total revenue, total profit, and profit margin?"
    )

    assert response.analysis.kind == "multi_kpi"
    assert response.analysis.kpis is not None
    assert len(response.analysis.kpis) == 3

    revenue, profit, margin = response.analysis.kpis
    assert (revenue.operation, revenue.column) == ("sum", "total_revenue")
    assert (profit.operation, profit.column) == ("sum", "total_profit")
    assert (margin.operation, margin.column) == ("ratio", "profit/revenue")
    assert revenue.value > 0
    assert margin.value == pytest.approx(profit.value / revenue.value)

    assert response.analysis.kpi is None
    assert response.query_count == 1
    assert response.chart is None
    assert any("chart" in limitation.lower() for limitation in response.limitations)


async def test_multi_kpi_percentage_scaled_ratio_is_normalized(
    seeded_engine: Engine,
) -> None:
    provider = ScriptedProvider(
        [
            structured_spec(
                QuerySpec(
                    metric="revenue",
                    metrics=["revenue", "profit", "profit_margin"],
                    question_type="lookup",
                )
            ),
            structured_sql(
                SqlGeneration(
                    sql=(
                        "SELECT "
                        "SUM(revenue) AS total_revenue, "
                        "SUM(profit) AS total_profit, "
                        "(SUM(profit) / SUM(revenue)) * 100 AS profit_margin "
                        "FROM sales"
                    ),
                    assumptions=[],
                    explanation="Total revenue, total profit, and percentage profit margin.",
                )
            ),
        ]
    )
    service = _service(seeded_engine, provider)

    response = await service.run(
        "What are our total revenue, total profit, and profit margin?"
    )

    assert response.analysis.kind == "multi_kpi"
    assert response.analysis.kpis is not None
    assert len(response.analysis.kpis) == 3

    revenue, profit, margin = response.analysis.kpis
    assert (revenue.operation, revenue.column) == ("sum", "total_revenue")
    assert (profit.operation, profit.column) == ("sum", "total_profit")
    assert (margin.operation, margin.column) == ("ratio", "profit/revenue")
    assert margin.value == pytest.approx(profit.value / revenue.value)


async def test_single_entry_metrics_list_still_uses_the_single_kpi_path(
    seeded_engine: Engine,
) -> None:
    provider = ScriptedProvider(
        [
            structured_spec(
                QuerySpec(metric="revenue", metrics=["revenue"], question_type="lookup")
            ),
            structured_sql(
                SqlGeneration(
                    sql="SELECT SUM(revenue) AS revenue FROM sales",
                    assumptions=[],
                    explanation="Total revenue.",
                )
            ),
        ]
    )
    service = _service(seeded_engine, provider)

    response = await service.run("What is total revenue?")

    assert response.analysis.kind == "kpi"
    assert response.analysis.kpis is None
    assert response.chart is not None


async def test_multi_kpi_rejects_an_unverifiable_ratio_instead_of_mislabelling_it(
    seeded_engine: Engine,
) -> None:
    provider = ScriptedProvider(
        [
            structured_spec(
                QuerySpec(
                    metric="revenue",
                    metrics=["revenue", "profit_margin"],
                    question_type="lookup",
                )
            ),
            structured_sql(
                SqlGeneration(
                    sql=(
                        "SELECT SUM(revenue) AS total_revenue, "
                        "SUM(revenue - cost) * 1.0 / SUM(revenue) AS profit_margin "
                        "FROM sales"
                    ),
                    assumptions=[],
                    explanation="Revenue and a margin the AST cannot verify as SUM(a) / SUM(b).",
                )
            ),
        ]
    )
    service = _service(seeded_engine, provider)

    with pytest.raises(AnalysisIncompatibleError, match=r"Could not verify.*profit_margin"):
        await service.run("What is our revenue and profit margin?")


async def test_multi_kpi_requires_exactly_one_result_row(seeded_engine: Engine) -> None:
    provider = ScriptedProvider(
        [
            structured_spec(
                QuerySpec(
                    metric="revenue",
                    metrics=["revenue", "profit"],
                    dimensions=["order_id"],
                    question_type="lookup",
                )
            ),
            structured_sql(
                SqlGeneration(
                    sql=(
                        "SELECT order_id, SUM(revenue) AS total_revenue, "
                        "SUM(profit) AS total_profit "
                        "FROM sales GROUP BY order_id LIMIT 3"
                    ),
                    assumptions=[],
                    explanation="Revenue and profit per order.",
                )
            ),
        ]
    )
    service = _service(seeded_engine, provider)

    with pytest.raises(AnalysisIncompatibleError, match="exactly 1 row"):
        await service.run("What are revenue and profit per order?")


async def test_multi_kpi_rejects_two_metrics_resolving_to_the_same_column(
    seeded_engine: Engine,
) -> None:
    provider = ScriptedProvider(
        [
            structured_spec(
                QuerySpec(
                    metric="revenue",
                    metrics=["revenue", "revenue"],
                    question_type="lookup",
                )
            ),
            structured_sql(
                SqlGeneration(
                    sql="SELECT SUM(revenue) AS total_revenue FROM sales",
                    assumptions=[],
                    explanation="Total revenue.",
                )
            ),
        ]
    )
    service = _service(seeded_engine, provider)

    with pytest.raises(AnalysisIncompatibleError, match="same result column"):
        await service.run("What is revenue and revenue?")
