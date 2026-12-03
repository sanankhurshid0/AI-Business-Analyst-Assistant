"""Tests for ``TrendAnalyzer`` (Phase 9, Checkpoint 9B).

The July-2026 dip test queries the real seeded database and asserts only the
*direction and rough magnitude* documented as ground truth in
``datasets/PATTERNS.md`` (a decline, not an exact planted percentage), so the
analyzer itself never hard-codes the pattern — only the test's assertion
reaches for the documented figure, as a sanity check on real data.
"""

from decimal import Decimal

import pytest
from sqlalchemy import Engine

from backend.analysis.errors import (
    AnalysisIncompatibleError,
    AnalysisInsufficientDataError,
    AnalysisTruncatedResultError,
)
from backend.analysis.trend import TrendAnalyzer
from backend.schemas.sql_execution import ExecutionResult
from backend.sql_safety.read_only_engine import create_read_only_engine, execute_read_only


def _url(engine: Engine) -> str:
    return engine.url.render_as_string(hide_password=False)


def _result(
    rows: list[dict[str, object]], *, columns: list[str], truncated: bool = False
) -> ExecutionResult:
    return ExecutionResult(
        columns=columns, rows=rows, row_count=len(rows), truncated=truncated, elapsed_ms=1.0
    )


@pytest.fixture
def analyzer() -> TrendAnalyzer:
    return TrendAnalyzer()


# -- Synthetic series, hand-computed expectations -------------------------------------


def test_rising_series_reports_correct_point_to_point_changes(analyzer: TrendAnalyzer) -> None:
    result = _result(
        [
            {"month": "2026-01", "revenue": 100.0},
            {"month": "2026-02", "revenue": 150.0},
            {"month": "2026-03", "revenue": 120.0},
        ],
        columns=["month", "revenue"],
    )

    trend = analyzer.analyze(result, period_column="month", value_column="revenue")

    assert [p.value for p in trend.points] == [100.0, 150.0, 120.0]
    assert trend.points[0].change_abs is None
    assert trend.points[0].direction is None
    assert trend.points[1].change_abs == pytest.approx(50.0)
    assert trend.points[1].change_pct == pytest.approx(0.5)
    assert trend.points[1].direction == "up"
    assert trend.points[2].change_abs == pytest.approx(-30.0)
    assert trend.points[2].change_pct == pytest.approx(-30.0 / 150.0)
    assert trend.points[2].direction == "down"
    assert trend.overall_change_abs == pytest.approx(20.0)
    assert trend.overall_change_pct == pytest.approx(0.2)


def test_rows_out_of_order_are_sorted_before_computing_changes(analyzer: TrendAnalyzer) -> None:
    # Deliberately supplied out of chronological order.
    result = _result(
        [
            {"month": "2026-03", "revenue": 120.0},
            {"month": "2026-01", "revenue": 100.0},
            {"month": "2026-02", "revenue": 150.0},
        ],
        columns=["month", "revenue"],
    )

    trend = analyzer.analyze(result, period_column="month", value_column="revenue")

    assert [p.period for p in trend.points] == ["2026-01", "2026-02", "2026-03"]
    assert [p.value for p in trend.points] == [100.0, 150.0, 120.0]


def test_linear_trend_fits_a_perfectly_straight_rising_series(analyzer: TrendAnalyzer) -> None:
    result = _result(
        [
            {"month": "2026-01", "revenue": 10.0},
            {"month": "2026-02", "revenue": 20.0},
            {"month": "2026-03", "revenue": 30.0},
            {"month": "2026-04", "revenue": 40.0},
        ],
        columns=["month", "revenue"],
    )

    trend = analyzer.analyze(result, period_column="month", value_column="revenue")

    assert trend.linear_trend is not None
    assert trend.linear_trend.slope == pytest.approx(10.0)
    assert trend.linear_trend.intercept == pytest.approx(10.0)
    assert trend.linear_trend.direction == "up"


def test_flat_series_has_zero_change_and_flat_direction(analyzer: TrendAnalyzer) -> None:
    result = _result(
        [
            {"month": "2026-01", "revenue": 100.0},
            {"month": "2026-02", "revenue": 100.0},
            {"month": "2026-03", "revenue": 100.0},
        ],
        columns=["month", "revenue"],
    )

    trend = analyzer.analyze(result, period_column="month", value_column="revenue")

    assert trend.points[1].direction == "flat"
    assert trend.points[1].change_abs == 0.0
    assert trend.overall_change_abs == 0.0
    assert trend.overall_change_pct == 0.0
    assert trend.linear_trend is not None
    assert trend.linear_trend.direction == "flat"
    assert trend.linear_trend.slope == pytest.approx(0.0)


def test_two_points_do_not_produce_a_linear_trend(analyzer: TrendAnalyzer) -> None:
    result = _result(
        [{"month": "2026-01", "revenue": 10.0}, {"month": "2026-02", "revenue": 20.0}],
        columns=["month", "revenue"],
    )

    trend = analyzer.analyze(result, period_column="month", value_column="revenue")

    assert trend.linear_trend is None
    assert trend.overall_change_abs == pytest.approx(10.0)


# -- Zero baseline: never an invented percentage ---------------------------------------


def test_zero_baseline_period_change_is_none_not_infinite(analyzer: TrendAnalyzer) -> None:
    result = _result(
        [{"month": "2026-01", "revenue": 0.0}, {"month": "2026-02", "revenue": 50.0}],
        columns=["month", "revenue"],
    )

    trend = analyzer.analyze(result, period_column="month", value_column="revenue")

    assert trend.points[1].change_abs == pytest.approx(50.0)
    assert trend.points[1].change_pct is None
    assert trend.overall_change_pct is None


# -- Missing values -----------------------------------------------------------------


def test_null_values_are_excluded_and_counted() -> None:
    analyzer = TrendAnalyzer()
    result = _result(
        [
            {"month": "2026-01", "revenue": 100.0},
            {"month": "2026-02", "revenue": None},
            {"month": "2026-03", "revenue": 120.0},
        ],
        columns=["month", "revenue"],
    )

    trend = analyzer.analyze(result, period_column="month", value_column="revenue")

    assert trend.row_count == 2
    assert trend.excluded_row_count == 1
    assert [p.period for p in trend.points] == ["2026-01", "2026-03"]


def test_a_non_numeric_value_raises_rather_than_being_skipped(analyzer: TrendAnalyzer) -> None:
    result = _result(
        [{"month": "2026-01", "revenue": "not a number"}, {"month": "2026-02", "revenue": 1.0}],
        columns=["month", "revenue"],
    )
    with pytest.raises(AnalysisInsufficientDataError, match="non-numeric"):
        analyzer.analyze(result, period_column="month", value_column="revenue")


# -- decimal.Decimal values (PostgreSQL NUMERIC/DECIMAL columns) -----------------------
#
# psycopg (PostgreSQL's driver) returns `decimal.Decimal` for `NUMERIC`/`DECIMAL`
# columns; these tests exercise that shape directly, independent of which database
# the rest of the suite happens to run against.


def test_decimal_values_are_accepted_and_compared_correctly(analyzer: TrendAnalyzer) -> None:
    result = _result(
        [
            {"month": "2026-01", "revenue": Decimal("100.50")},
            {"month": "2026-02", "revenue": Decimal("80.25")},
            {"month": "2026-03", "revenue": Decimal("120.75")},
        ],
        columns=["month", "revenue"],
    )

    trend = analyzer.analyze(result, period_column="month", value_column="revenue")

    assert [p.value for p in trend.points] == pytest.approx([100.5, 80.25, 120.75])
    assert trend.points[1].change_abs == pytest.approx(80.25 - 100.5)
    assert trend.points[1].direction == "down"
    assert trend.overall_change_abs == pytest.approx(120.75 - 100.5)


def test_a_negative_and_zero_decimal_are_handled_correctly(analyzer: TrendAnalyzer) -> None:
    result = _result(
        [
            {"month": "2026-01", "revenue": Decimal("0")},
            {"month": "2026-02", "revenue": Decimal("-50.00")},
        ],
        columns=["month", "revenue"],
    )

    trend = analyzer.analyze(result, period_column="month", value_column="revenue")

    assert trend.points[0].value == pytest.approx(0.0)
    assert trend.points[1].value == pytest.approx(-50.0)
    # previous period's value is exactly zero, so change_pct must be None, never inf.
    assert trend.points[1].change_pct is None


def test_a_null_among_decimal_values_is_excluded_not_treated_as_zero(
    analyzer: TrendAnalyzer,
) -> None:
    result = _result(
        [
            {"month": "2026-01", "revenue": Decimal("100.00")},
            {"month": "2026-02", "revenue": None},
            {"month": "2026-03", "revenue": Decimal("120.00")},
        ],
        columns=["month", "revenue"],
    )

    trend = analyzer.analyze(result, period_column="month", value_column="revenue")

    assert trend.row_count == 2
    assert trend.excluded_row_count == 1


# -- Insufficient periods ------------------------------------------------------------


def test_a_single_period_is_rejected(analyzer: TrendAnalyzer) -> None:
    result = _result([{"month": "2026-01", "revenue": 100.0}], columns=["month", "revenue"])
    with pytest.raises(AnalysisInsufficientDataError, match="at least 2 periods"):
        analyzer.analyze(result, period_column="month", value_column="revenue")


def test_an_empty_result_is_rejected(analyzer: TrendAnalyzer) -> None:
    result = _result([], columns=["month", "revenue"])
    with pytest.raises(AnalysisInsufficientDataError):
        analyzer.analyze(result, period_column="month", value_column="revenue")


# -- Invalid/ambiguous ordering -------------------------------------------------------


def test_an_unparseable_period_is_rejected(analyzer: TrendAnalyzer) -> None:
    result = _result(
        [{"month": "not a date", "revenue": 1.0}, {"month": "2026-02", "revenue": 2.0}],
        columns=["month", "revenue"],
    )
    with pytest.raises(AnalysisIncompatibleError, match="date-like"):
        analyzer.analyze(result, period_column="month", value_column="revenue")


def test_a_duplicate_period_is_rejected(analyzer: TrendAnalyzer) -> None:
    result = _result(
        [{"month": "2026-01", "revenue": 1.0}, {"month": "2026-01", "revenue": 2.0}],
        columns=["month", "revenue"],
    )
    with pytest.raises(AnalysisIncompatibleError, match="duplicate"):
        analyzer.analyze(result, period_column="month", value_column="revenue")


def test_full_iso_dates_are_also_accepted(analyzer: TrendAnalyzer) -> None:
    result = _result(
        [
            {"day": "2026-07-01", "revenue": 10.0},
            {"day": "2026-07-02", "revenue": 20.0},
        ],
        columns=["day", "revenue"],
    )
    trend = analyzer.analyze(result, period_column="day", value_column="revenue")
    assert trend.overall_change_abs == pytest.approx(10.0)


# -- Truncation and missing columns ---------------------------------------------------


def test_a_truncated_result_is_rejected(analyzer: TrendAnalyzer) -> None:
    result = _result(
        [{"month": "2026-01", "revenue": 1.0}, {"month": "2026-02", "revenue": 2.0}],
        columns=["month", "revenue"],
        truncated=True,
    )
    with pytest.raises(AnalysisTruncatedResultError, match="truncated"):
        analyzer.analyze(result, period_column="month", value_column="revenue")


def test_a_missing_value_column_is_rejected(analyzer: TrendAnalyzer) -> None:
    result = _result(
        [{"month": "2026-01"}, {"month": "2026-02"}],
        columns=["month"],
    )
    with pytest.raises(AnalysisInsufficientDataError):
        analyzer.analyze(result, period_column="month", value_column="revenue")


def test_a_missing_period_column_is_rejected(analyzer: TrendAnalyzer) -> None:
    result = _result(
        [{"revenue": 1.0}, {"revenue": 2.0}],
        columns=["revenue"],
    )
    with pytest.raises(AnalysisInsufficientDataError):
        analyzer.analyze(result, period_column="month", value_column="revenue")


# -- Determinism -----------------------------------------------------------------------


def test_identical_inputs_produce_identical_output(analyzer: TrendAnalyzer) -> None:
    rows = [
        {"month": "2026-01", "revenue": 100.0},
        {"month": "2026-02", "revenue": 150.0},
        {"month": "2026-03", "revenue": 90.0},
    ]
    first = analyzer.analyze(
        _result(list(rows), columns=["month", "revenue"]),
        period_column="month",
        value_column="revenue",
    )
    second = analyzer.analyze(
        _result(list(rows), columns=["month", "revenue"]),
        period_column="month",
        value_column="revenue",
    )
    assert first == second


# -- Real seeded data: the July 2026 dip (datasets/PATTERNS.md, pattern 1) ------------


def test_july_2026_dip_is_detected_as_a_decline_against_the_real_seeded_database(
    seeded_engine: Engine,
) -> None:
    read_only = create_read_only_engine(_url(seeded_engine))
    raw = execute_read_only(
        "SELECT strftime('%Y-%m', order_date) AS month, SUM(s.revenue) AS revenue "
        "FROM sales s JOIN orders o ON o.order_id = s.order_id "
        "WHERE order_date >= '2026-05-01' AND order_date < '2026-09-01' "
        "GROUP BY month ORDER BY month",
        engine=read_only,
        row_limit=1000,
        timeout_seconds=30.0,
    )
    assert raw.truncated is False
    assert [row["month"] for row in raw.rows] == ["2026-05", "2026-06", "2026-07", "2026-08"]

    analyzer = TrendAnalyzer()
    trend = analyzer.analyze(raw, period_column="month", value_column="revenue")

    july_point = trend.points[2]
    august_point = trend.points[3]
    assert july_point.period == "2026-07"
    assert july_point.direction == "down"
    # datasets/PATTERNS.md states roughly a 24% July decline; assert direction
    # and a generous magnitude band rather than the exact documented figure,
    # since the analyzer itself must never hard-code the planted pattern.
    assert july_point.change_pct is not None
    assert -0.40 < july_point.change_pct < -0.10
    assert august_point.direction == "up"
