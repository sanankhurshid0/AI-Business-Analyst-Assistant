"""Tests for ``RootCauseAnalyzer`` (Phase 9, Checkpoint 9C).

Most tests use a small fake ``query_runner`` (a plain async function over a
dict of scripted ``SqlExecuteResponse``s) so the multi-query orchestration
logic — stopping early, respecting the query budget, deduplicating follow-up
questions — can be tested fast and deterministically, without a real LLM or
database. One integration test (at the bottom) wires a real
``SqlExecutionPipeline`` against the real seeded database, with only the LLM
scripted, and reproduces ``datasets/PATTERNS.md`` pattern 1 end to end,
confirming ``query_runner`` really is just ``SqlExecutionPipeline.run`` with
nothing bypassed.
"""

import pytest
from sqlalchemy import Engine

from backend.agents import SqlExecutionPipeline
from backend.analysis.errors import AnalysisTruncatedResultError
from backend.analysis.root_cause import QueryRunner, RootCauseAnalyzer
from backend.llm.base import StructuredResponse
from backend.repositories.schema_repository import SchemaRepository
from backend.repositories.table_repository import TableRepository
from backend.schemas.query_spec import QuerySpec
from backend.schemas.sql_execution import ExecutionResult
from backend.schemas.sql_generation import SqlGeneration
from backend.schemas.text_to_sql import SqlExecuteResponse
from backend.services.schema_service import SchemaService
from backend.sql_safety.read_only_engine import create_read_only_engine
from tests.fakes import ScriptedProvider


def _url(engine: Engine) -> str:
    return engine.url.render_as_string(hide_password=False)


def _execution_result(rows: list[dict[str, object]], *, columns: list[str]) -> ExecutionResult:
    return ExecutionResult(
        columns=columns, rows=rows, row_count=len(rows), truncated=False, elapsed_ms=1.0
    )


def _response(question: str, sql: str, result: ExecutionResult) -> SqlExecuteResponse:
    return SqlExecuteResponse(
        question=question,
        query_spec=QuerySpec(metric="revenue"),
        sql=sql,
        assumptions=[],
        explanation="test",
        attempts=1,
        retries=[],
        dialect="sqlite",
        provider="scripted",
        model="test-model",
        result=result,
        intent_latency_ms=0.0,
        validation_latency_ms=0.0,
        execution_latency_ms=0.0,
        total_latency_ms=0.0,
    )


def _fake_runner(script: dict[str, SqlExecuteResponse]) -> QueryRunner:
    """An async query_runner backed by an exact-match dict, for fast unit tests.

    Raises ``AssertionError`` with the unexpected question on a miss, so a
    wrongly-templated follow-up question fails loudly rather than hanging.
    """

    async def runner(question: str) -> SqlExecuteResponse:
        if question not in script:
            raise AssertionError(f"RootCauseAnalyzer asked an unscripted question: {question!r}")
        return script[question]

    return runner


PRIMARY_QUESTION = "monthly revenue for 2026-06 and 2026-07"
CATEGORY_QUESTION = "revenue by category and month for 2026-06 and 2026-07"
REGION_QUESTION = "revenue by region and month for 2026-06 and 2026-07"

DECLINING_PRIMARY = _execution_result(
    [{"month": "2026-06", "revenue": 100.0}, {"month": "2026-07", "revenue": 60.0}],
    columns=["month", "revenue"],
)
FLAT_PRIMARY = _execution_result(
    [{"month": "2026-06", "revenue": 100.0}, {"month": "2026-07", "revenue": 100.0}],
    columns=["month", "revenue"],
)
CATEGORY_BREAKDOWN_DOMINANT = _execution_result(
    [
        {"category": "Electronics", "month": "2026-06", "revenue": 70.0},
        {"category": "Electronics", "month": "2026-07", "revenue": 20.0},
        {"category": "Furniture", "month": "2026-06", "revenue": 30.0},
        {"category": "Furniture", "month": "2026-07", "revenue": 40.0},
    ],
    columns=["category", "month", "revenue"],
)
REGION_BREAKDOWN = _execution_result(
    [
        {"region": "West", "month": "2026-06", "revenue": 60.0},
        {"region": "West", "month": "2026-07", "revenue": 36.0},
        {"region": "East", "month": "2026-06", "revenue": 40.0},
        {"region": "East", "month": "2026-07", "revenue": 24.0},
    ],
    columns=["region", "month", "revenue"],
)


@pytest.fixture
def analyzer() -> RootCauseAnalyzer:
    return RootCauseAnalyzer()


# -- Stops once a dimension explains enough of the change ------------------------------


async def test_stops_after_the_first_dimension_that_explains_enough(
    analyzer: RootCauseAnalyzer,
) -> None:
    runner = _fake_runner(
        {
            PRIMARY_QUESTION: _response(PRIMARY_QUESTION, "SELECT 1", DECLINING_PRIMARY),
            CATEGORY_QUESTION: _response(
                CATEGORY_QUESTION, "SELECT 2", CATEGORY_BREAKDOWN_DOMINANT
            ),
            # REGION_QUESTION is deliberately not scripted: if the analyzer asks
            # it, _fake_runner raises, failing the test.
        }
    )

    result = await analyzer.run(
        PRIMARY_QUESTION,
        metric_column="revenue",
        period_column="month",
        candidate_dimensions=["category", "region"],
        query_runner=runner,
        max_queries=4,
    )

    assert result.resolved is True
    assert len(result.queries) == 2  # primary + category only, region never asked
    assert result.baseline_period == "2026-06"
    assert result.target_period == "2026-07"
    assert result.overall_change_abs == pytest.approx(-40.0)
    top = result.findings[0]
    assert top.dimension == "category"
    assert top.key == "Electronics"
    assert top.supporting_query_index == 1


# -- Query budget is respected -----------------------------------------------------------


async def test_respects_the_max_queries_budget(analyzer: RootCauseAnalyzer) -> None:
    runner = _fake_runner(
        {
            PRIMARY_QUESTION: _response(PRIMARY_QUESTION, "SELECT 1", DECLINING_PRIMARY),
            CATEGORY_QUESTION: _response(
                CATEGORY_QUESTION, "SELECT 2", CATEGORY_BREAKDOWN_DOMINANT
            ),
        }
    )

    # An unreachable threshold forces the analyzer to keep trying dimensions
    # until the budget runs out, rather than stopping early.
    result = await analyzer.run(
        PRIMARY_QUESTION,
        metric_column="revenue",
        period_column="month",
        candidate_dimensions=["category", "region"],
        query_runner=runner,
        max_queries=2,
        contribution_threshold=10.0,
    )

    assert len(result.queries) == 2  # primary + one breakdown; budget exhausted
    assert result.resolved is False
    assert result.limitations != []


# -- Deduplicates repeated follow-up questions -------------------------------------------


async def test_does_not_repeat_an_identical_follow_up_question(analyzer: RootCauseAnalyzer) -> None:
    runner = _fake_runner(
        {
            PRIMARY_QUESTION: _response(PRIMARY_QUESTION, "SELECT 1", DECLINING_PRIMARY),
            CATEGORY_QUESTION: _response(
                CATEGORY_QUESTION, "SELECT 2", CATEGORY_BREAKDOWN_DOMINANT
            ),
        }
    )

    result = await analyzer.run(
        PRIMARY_QUESTION,
        metric_column="revenue",
        period_column="month",
        candidate_dimensions=["category", "category"],  # same dimension listed twice
        query_runner=runner,
        max_queries=4,
    )

    assert len(result.queries) == 2  # the duplicate "category" breakdown was skipped
# -- Overall increase: investigate the first-to-last period -------------------------------


async def test_overall_increase_is_investigated(analyzer: RootCauseAnalyzer) -> None:
    increasing_primary = _execution_result(
        [
            {"month": "2026-06", "revenue": 100.0},
            {"month": "2026-07", "revenue": 150.0},
        ],
        columns=["month", "revenue"],
    )
    increasing_breakdown = _execution_result(
        [
            {"category": "Electronics", "month": "2026-06", "revenue": 60.0},
            {"category": "Electronics", "month": "2026-07", "revenue": 100.0},
            {"category": "Furniture", "month": "2026-06", "revenue": 40.0},
            {"category": "Furniture", "month": "2026-07", "revenue": 50.0},
        ],
        columns=["category", "month", "revenue"],
    )

    runner = _fake_runner(
        {
            PRIMARY_QUESTION: _response(PRIMARY_QUESTION, "SELECT 1", increasing_primary),
            CATEGORY_QUESTION: _response(
                CATEGORY_QUESTION, "SELECT 2", increasing_breakdown
            ),
        }
    )

    result = await analyzer.run(
        PRIMARY_QUESTION,
        metric_column="revenue",
        period_column="month",
        candidate_dimensions=["category"],
        query_runner=runner,
        max_queries=4,
    )

    assert result.baseline_period == "2026-06"
    assert result.target_period == "2026-07"
    assert result.overall_change_abs == pytest.approx(50.0)
    assert result.overall_change_pct == pytest.approx(0.5)
    assert len(result.queries) == 2
    assert result.resolved is True

# -- Overall increase uses the first and last periods -------------------------------------


async def test_overall_increase_uses_first_and_last_period(
    analyzer: RootCauseAnalyzer,
) -> None:
    increasing_primary = _execution_result(
        [
            {"month": "2026-06", "revenue": 100.0},
            {"month": "2026-07", "revenue": 120.0},
            {"month": "2026-08", "revenue": 150.0},
        ],
        columns=["month", "revenue"],
    )
    increasing_breakdown = _execution_result(
        [
            {"category": "Electronics", "month": "2026-06", "revenue": 60.0},
            {"category": "Electronics", "month": "2026-08", "revenue": 100.0},
            {"category": "Furniture", "month": "2026-06", "revenue": 40.0},
            {"category": "Furniture", "month": "2026-08", "revenue": 50.0},
        ],
        columns=["category", "month", "revenue"],
    )

    first_last_category_question = (
         "revenue by category and month for 2026-06 and 2026-08"
    )
    runner = _fake_runner(
        {
            PRIMARY_QUESTION: _response(PRIMARY_QUESTION, "SELECT 1", increasing_primary),
            first_last_category_question: _response(
                first_last_category_question, "SELECT 2", increasing_breakdown
            ),
        }
    )

    result = await analyzer.run(
        PRIMARY_QUESTION,
        metric_column="revenue",
        period_column="month",
        candidate_dimensions=["category"],
        query_runner=runner,
        max_queries=4,
    )

    assert result.baseline_period == "2026-06"
    assert result.target_period == "2026-08"
    assert result.overall_change_abs == pytest.approx(50.0)
    assert result.overall_change_pct == pytest.approx(0.5)
    assert len(result.queries) == 2
    assert result.resolved is True

# -- No decline: no breakdown queries are issued at all -----------------------------------


async def test_no_decline_found_is_reported_without_any_breakdown_queries(
    analyzer: RootCauseAnalyzer,
) -> None:
    runner = _fake_runner({PRIMARY_QUESTION: _response(PRIMARY_QUESTION, "SELECT 1", FLAT_PRIMARY)})

    result = await analyzer.run(
        PRIMARY_QUESTION,
        metric_column="revenue",
        period_column="month",
        candidate_dimensions=["category", "region"],
        query_runner=runner,
        max_queries=4,
    )

    assert result.resolved is False
    assert len(result.queries) == 1  # only the primary query; no invented cause
    assert result.findings == []
    assert "No declining period" in result.limitations[0]


# -- A query_runner failure propagates rather than being swallowed into a guess -----------


async def test_a_query_runner_failure_on_the_primary_query_propagates(
    analyzer: RootCauseAnalyzer,
) -> None:
    async def failing_runner(question: str) -> SqlExecuteResponse:
        raise RuntimeError("the query pipeline failed")

    with pytest.raises(RuntimeError, match="the query pipeline failed"):
        await analyzer.run(
            PRIMARY_QUESTION,
            metric_column="revenue",
            period_column="month",
            candidate_dimensions=["category"],
            query_runner=failing_runner,
            max_queries=4,
        )


async def test_a_query_runner_failure_on_a_follow_up_query_propagates(
    analyzer: RootCauseAnalyzer,
) -> None:
    async def failing_on_breakdown(question: str) -> SqlExecuteResponse:
        if question == PRIMARY_QUESTION:
            return _response(PRIMARY_QUESTION, "SELECT 1", DECLINING_PRIMARY)
        raise RuntimeError("the follow-up query pipeline failed")

    # A failure here is a real infrastructure problem (e.g. validation
    # exhausted, execution timeout), not "insufficient evidence" — it must
    # surface as an error, never be swallowed into a quiet, unresolved result.
    with pytest.raises(RuntimeError, match="the follow-up query pipeline failed"):
        await analyzer.run(
            PRIMARY_QUESTION,
            metric_column="revenue",
            period_column="month",
            candidate_dimensions=["category"],
            query_runner=failing_on_breakdown,
            max_queries=4,
        )


# -- Truncated results: the primary query's truncation is never silently accepted ---------


async def test_a_truncated_primary_result_is_rejected(analyzer: RootCauseAnalyzer) -> None:
    truncated_primary = _execution_result(
        [{"month": "2026-06", "revenue": 100.0}, {"month": "2026-07", "revenue": 60.0}],
        columns=["month", "revenue"],
    ).model_copy(update={"truncated": True})
    runner = _fake_runner(
        {PRIMARY_QUESTION: _response(PRIMARY_QUESTION, "SELECT 1", truncated_primary)}
    )

    with pytest.raises(AnalysisTruncatedResultError, match="truncated"):
        await analyzer.run(
            PRIMARY_QUESTION,
            metric_column="revenue",
            period_column="month",
            candidate_dimensions=["category"],
            query_runner=runner,
            max_queries=4,
        )


async def test_a_truncated_breakdown_result_is_skipped_not_fatal(
    analyzer: RootCauseAnalyzer,
) -> None:
    truncated_breakdown = CATEGORY_BREAKDOWN_DOMINANT.model_copy(update={"truncated": True})
    runner = _fake_runner(
        {
            PRIMARY_QUESTION: _response(PRIMARY_QUESTION, "SELECT 1", DECLINING_PRIMARY),
            CATEGORY_QUESTION: _response(CATEGORY_QUESTION, "SELECT 2", truncated_breakdown),
        }
    )

    # A truncated breakdown for one dimension must not crash the whole
    # analysis — it is treated like any other unusable breakdown: the query
    # is still recorded, but it produces no finding, and the overall result
    # reports insufficient evidence rather than raising.
    result = await analyzer.run(
        PRIMARY_QUESTION,
        metric_column="revenue",
        period_column="month",
        candidate_dimensions=["category"],
        query_runner=runner,
        max_queries=4,
    )

    assert result.findings == []
    assert result.resolved is False
    assert len(result.queries) == 2


# -- Mismatched period labels: the dimension is skipped, not a wrong finding -------------


async def test_a_breakdown_with_mismatched_period_labels_is_skipped_not_misread(
    analyzer: RootCauseAnalyzer,
) -> None:
    mismatched = _execution_result(
        [
            {"category": "Electronics", "month": "June", "revenue": 70.0},
            {"category": "Electronics", "month": "July", "revenue": 20.0},
        ],
        columns=["category", "month", "revenue"],
    )
    runner = _fake_runner(
        {
            PRIMARY_QUESTION: _response(PRIMARY_QUESTION, "SELECT 1", DECLINING_PRIMARY),
            CATEGORY_QUESTION: _response(CATEGORY_QUESTION, "SELECT 2", mismatched),
        }
    )

    result = await analyzer.run(
        PRIMARY_QUESTION,
        metric_column="revenue",
        period_column="month",
        candidate_dimensions=["category"],
        query_runner=runner,
        max_queries=4,
    )

    assert result.findings == []
    assert result.resolved is False
    assert len(result.queries) == 2  # the query was still made and recorded...
    assert result.queries[1].purpose == "category breakdown"  # ...just produced no finding


# -- Every finding cites a real, valid supporting query --------------------------------


async def test_every_finding_cites_a_valid_supporting_query_index(
    analyzer: RootCauseAnalyzer,
) -> None:
    runner = _fake_runner(
        {
            PRIMARY_QUESTION: _response(PRIMARY_QUESTION, "SELECT 1", DECLINING_PRIMARY),
            CATEGORY_QUESTION: _response(
                CATEGORY_QUESTION, "SELECT 2", CATEGORY_BREAKDOWN_DOMINANT
            ),
        }
    )

    result = await analyzer.run(
        PRIMARY_QUESTION,
        metric_column="revenue",
        period_column="month",
        candidate_dimensions=["category"],
        query_runner=runner,
        max_queries=4,
    )

    for finding in result.findings:
        assert 0 <= finding.supporting_query_index < len(result.queries)
        cited = result.queries[finding.supporting_query_index]
        assert cited.purpose == f"{finding.dimension} breakdown"


# -- Determinism --------------------------------------------------------------------------


async def test_identical_inputs_produce_identical_output(analyzer: RootCauseAnalyzer) -> None:
    def make_runner() -> QueryRunner:
        return _fake_runner(
            {
                PRIMARY_QUESTION: _response(PRIMARY_QUESTION, "SELECT 1", DECLINING_PRIMARY),
                CATEGORY_QUESTION: _response(
                    CATEGORY_QUESTION, "SELECT 2", CATEGORY_BREAKDOWN_DOMINANT
                ),
            }
        )

    kwargs = dict(
        metric_column="revenue",
        period_column="month",
        candidate_dimensions=["category"],
        max_queries=4,
    )
    first = await analyzer.run(PRIMARY_QUESTION, query_runner=make_runner(), **kwargs)  # type: ignore[arg-type]
    second = await analyzer.run(PRIMARY_QUESTION, query_runner=make_runner(), **kwargs)  # type: ignore[arg-type]
    assert first == second


# -- Real seeded data, real SqlExecutionPipeline: the July 2026 dip ---------------------


def structured_spec(spec: QuerySpec) -> StructuredResponse[QuerySpec]:
    return StructuredResponse(data=spec, provider="scripted", model="test-model")


def structured_sql(sql: SqlGeneration) -> StructuredResponse[SqlGeneration]:
    return StructuredResponse(data=sql, provider="scripted", model="test-model")


async def test_july_2026_dip_root_cause_against_the_real_pipeline(seeded_engine: Engine) -> None:
    read_only = create_read_only_engine(_url(seeded_engine))
    schema_service = SchemaService(SchemaRepository(seeded_engine), TableRepository(seeded_engine))

    primary_spec = QuerySpec(metric="revenue", dimensions=["month"])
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

    provider = ScriptedProvider(
        [
            structured_spec(primary_spec),
            structured_sql(primary_sql),
            structured_spec(category_spec),
            structured_sql(category_sql),
        ]
    )
    pipeline = SqlExecutionPipeline(
        provider,
        schema_service,
        engine=read_only,
        max_retries=3,
        row_limit=1000,
        timeout_seconds=30.0,
    )

    async def runner(question: str) -> SqlExecuteResponse:
        return await pipeline.run(question)

    analyzer = RootCauseAnalyzer()
    result = await analyzer.run(
        "monthly revenue for June and July 2026",
        metric_column="revenue",
        period_column="month",
        candidate_dimensions=["category"],
        query_runner=runner,
        max_queries=4,
    )

    assert result.overall_change_abs < 0
    assert len(result.queries) == 2
    assert result.queries[0].sql == primary_sql.sql
    assert result.queries[1].sql == category_sql.sql
    assert result.resolved is True
    top = result.findings[0]
    assert top.dimension == "category"
    assert top.key == "Electronics"
    # datasets/PATTERNS.md: Electronics explains most of the July drop.
    assert top.contribution_pct > 0.4


# =========================================================================
# Post-9D correctness fix: period labels are matched as parsed dates, not
# raw text (audit-identified Limitation 3). The existing
# ``test_a_breakdown_with_mismatched_period_labels_is_skipped_not_misread``
# test above is a *genuinely* unparseable-label case ("June"/"July") and is
# deliberately left unchanged: that dimension must keep being skipped, not
# reconciled, with or without this fix. These new tests cover the actual
# defect (equivalent-but-differently-formatted machine-parseable labels) and
# the other period-normalization edge cases.
# =========================================================================


async def test_breakdown_with_yyyy_mm_dd_labels_now_matches_yyyy_mm_primary(
    analyzer: RootCauseAnalyzer,
) -> None:
    """Regression test for the exact previously-identified defect.

    Before the fix, ``"2026-06"`` (primary) vs ``"2026-06-01"`` (breakdown)
    failed a raw string-equality match and this dimension was silently
    skipped, producing no finding even though the breakdown data was good.
    """
    day_formatted_breakdown = _execution_result(
        [
            {"category": "Electronics", "month": "2026-06-01", "revenue": 70.0},
            {"category": "Electronics", "month": "2026-07-01", "revenue": 20.0},
            {"category": "Furniture", "month": "2026-06-01", "revenue": 30.0},
            {"category": "Furniture", "month": "2026-07-01", "revenue": 40.0},
        ],
        columns=["category", "month", "revenue"],
    )
    runner = _fake_runner(
        {
            PRIMARY_QUESTION: _response(PRIMARY_QUESTION, "SELECT 1", DECLINING_PRIMARY),
            CATEGORY_QUESTION: _response(CATEGORY_QUESTION, "SELECT 2", day_formatted_breakdown),
        }
    )

    result = await analyzer.run(
        PRIMARY_QUESTION,
        metric_column="revenue",
        period_column="month",
        candidate_dimensions=["category"],
        query_runner=runner,
        max_queries=4,
    )

    assert result.resolved is True
    assert result.findings != []
    top = result.findings[0]
    assert top.dimension == "category"
    assert top.key == "Electronics"


async def test_breakdown_with_real_date_objects_matches_yyyy_mm_primary(
    analyzer: RootCauseAnalyzer,
) -> None:
    """A real ``date`` object (as a DB driver may return instead of text) should also match.

    ``_parse_period`` explicitly supports a real ``date``/``datetime`` value,
    not just ISO/year-month strings, so this exercises that branch alongside
    the string-format cases.
    """
    from datetime import date as _date

    date_object_breakdown = _execution_result(
        [
            {"category": "Electronics", "month": _date(2026, 6, 1), "revenue": 70.0},
            {"category": "Electronics", "month": _date(2026, 7, 1), "revenue": 20.0},
            {"category": "Furniture", "month": _date(2026, 6, 1), "revenue": 30.0},
            {"category": "Furniture", "month": _date(2026, 7, 1), "revenue": 40.0},
        ],
        columns=["category", "month", "revenue"],
    )
    runner = _fake_runner(
        {
            PRIMARY_QUESTION: _response(PRIMARY_QUESTION, "SELECT 1", DECLINING_PRIMARY),
            CATEGORY_QUESTION: _response(CATEGORY_QUESTION, "SELECT 2", date_object_breakdown),
        }
    )

    result = await analyzer.run(
        PRIMARY_QUESTION,
        metric_column="revenue",
        period_column="month",
        candidate_dimensions=["category"],
        query_runner=runner,
        max_queries=4,
    )

    assert result.resolved is True
    assert result.findings != []
    assert result.findings[0].key == "Electronics"


async def test_breakdown_with_full_iso_datetime_text_is_skipped_not_fatal(
    analyzer: RootCauseAnalyzer,
) -> None:
    """A full ``"...T00:00:00"`` datetime string is genuinely outside what
    ``_parse_period`` recognizes (it accepts ISO *dates* and year-month, not
    ISO datetimes-as-text) — this is the documented residual limitation, not
    a regression. It must still fail safely: excluded, not fatal, no guess.
    """
    datetime_text_breakdown = _execution_result(
        [
            {"category": "Electronics", "month": "2026-06-01T00:00:00", "revenue": 70.0},
            {"category": "Electronics", "month": "2026-07-01T00:00:00", "revenue": 20.0},
        ],
        columns=["category", "month", "revenue"],
    )
    runner = _fake_runner(
        {
            PRIMARY_QUESTION: _response(PRIMARY_QUESTION, "SELECT 1", DECLINING_PRIMARY),
            CATEGORY_QUESTION: _response(CATEGORY_QUESTION, "SELECT 2", datetime_text_breakdown),
        }
    )

    result = await analyzer.run(
        PRIMARY_QUESTION,
        metric_column="revenue",
        period_column="month",
        candidate_dimensions=["category"],
        query_runner=runner,
        max_queries=4,
    )

    assert result.findings == []
    assert result.resolved is False
    assert len(result.queries) == 2


async def test_breakdown_with_invalid_date_values_is_skipped_not_fatal(
    analyzer: RootCauseAnalyzer,
) -> None:
    """A row with a syntactically date-like but calendrically invalid value (month 13).

    Must not crash the run; the unparseable rows are simply excluded from
    both slices, same as any other unusable breakdown.
    """
    invalid_date_breakdown = _execution_result(
        [
            {"category": "Electronics", "month": "2026-13-01", "revenue": 70.0},
            {"category": "Electronics", "month": "2026-07", "revenue": 20.0},
        ],
        columns=["category", "month", "revenue"],
    )
    runner = _fake_runner(
        {
            PRIMARY_QUESTION: _response(PRIMARY_QUESTION, "SELECT 1", DECLINING_PRIMARY),
            CATEGORY_QUESTION: _response(CATEGORY_QUESTION, "SELECT 2", invalid_date_breakdown),
        }
    )

    result = await analyzer.run(
        PRIMARY_QUESTION,
        metric_column="revenue",
        period_column="month",
        candidate_dimensions=["category"],
        query_runner=runner,
        max_queries=4,
    )

    # The '2026-13-01' row can't be parsed, so the baseline slice ends up
    # empty; that is insufficient data for this one dimension, not a crash
    # and not a fabricated finding.
    assert result.findings == []
    assert result.resolved is False
    assert len(result.queries) == 2


async def test_breakdown_with_missing_period_values_is_skipped_not_fatal(
    analyzer: RootCauseAnalyzer,
) -> None:
    """A row with ``None`` for the period column must not crash the run."""
    missing_period_breakdown = _execution_result(
        [
            {"category": "Electronics", "month": None, "revenue": 70.0},
            {"category": "Electronics", "month": "2026-07", "revenue": 20.0},
            {"category": "Furniture", "month": "2026-06", "revenue": 30.0},
            {"category": "Furniture", "month": "2026-07", "revenue": 40.0},
        ],
        columns=["category", "month", "revenue"],
    )
    runner = _fake_runner(
        {
            PRIMARY_QUESTION: _response(PRIMARY_QUESTION, "SELECT 1", DECLINING_PRIMARY),
            CATEGORY_QUESTION: _response(CATEGORY_QUESTION, "SELECT 2", missing_period_breakdown),
        }
    )

    result = await analyzer.run(
        PRIMARY_QUESTION,
        metric_column="revenue",
        period_column="month",
        candidate_dimensions=["category"],
        query_runner=runner,
        max_queries=4,
    )

    # Must not raise. The None-period row is excluded from the baseline
    # slice for Electronics; Furniture still has both periods present.
    assert len(result.queries) == 2
    assert result.resolved in (True, False)  # ran to completion either way


async def test_breakdown_with_genuinely_different_periods_is_not_misread_as_equivalent(
    analyzer: RootCauseAnalyzer,
) -> None:
    """Parsed-date matching must not conflate genuinely different periods.

    The breakdown's rows are for 2025, not 2026 — different years, so a
    correct date comparison finds no overlap with the baseline/target
    periods at all, exactly like the pre-existing mismatched-label test.
    """
    different_year_breakdown = _execution_result(
        [
            {"category": "Electronics", "month": "2025-06", "revenue": 70.0},
            {"category": "Electronics", "month": "2025-07", "revenue": 20.0},
        ],
        columns=["category", "month", "revenue"],
    )
    runner = _fake_runner(
        {
            PRIMARY_QUESTION: _response(PRIMARY_QUESTION, "SELECT 1", DECLINING_PRIMARY),
            CATEGORY_QUESTION: _response(CATEGORY_QUESTION, "SELECT 2", different_year_breakdown),
        }
    )

    result = await analyzer.run(
        PRIMARY_QUESTION,
        metric_column="revenue",
        period_column="month",
        candidate_dimensions=["category"],
        query_runner=runner,
        max_queries=4,
    )

    assert result.findings == []
    assert result.resolved is False
