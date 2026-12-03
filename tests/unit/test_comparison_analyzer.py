"""Tests for ``ComparisonAnalyzer`` (Phase 9, Checkpoint 9C)."""

from decimal import Decimal

import pytest
from sqlalchemy import Engine, text

from backend.analysis.comparison import ComparisonAnalyzer
from backend.analysis.errors import (
    AnalysisIncompatibleError,
    AnalysisInsufficientDataError,
    AnalysisTruncatedResultError,
)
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
def analyzer() -> ComparisonAnalyzer:
    return ComparisonAnalyzer()


# -- Grouped comparison, hand-computed ----------------------------------------------


def test_grouped_comparison_computes_change_per_group(analyzer: ComparisonAnalyzer) -> None:
    baseline = _result(
        [{"category": "Electronics", "revenue": 100.0}, {"category": "Furniture", "revenue": 50.0}],
        columns=["category", "revenue"],
    )
    comparison = _result(
        [{"category": "Electronics", "revenue": 80.0}, {"category": "Furniture", "revenue": 60.0}],
        columns=["category", "revenue"],
    )

    result = analyzer.compare(baseline, comparison, value_column="revenue", group_column="category")

    by_key = {g.key: g for g in result.groups}
    assert by_key["Electronics"].status == "present_in_both"
    assert by_key["Electronics"].change_abs == pytest.approx(-20.0)
    assert by_key["Electronics"].change_pct == pytest.approx(-0.2)
    assert by_key["Furniture"].change_abs == pytest.approx(10.0)
    assert result.baseline_total == pytest.approx(150.0)
    assert result.comparison_total == pytest.approx(140.0)
    assert result.total_change_abs == pytest.approx(-10.0)
    assert result.total_change_pct == pytest.approx(-10.0 / 150.0)


def test_a_group_that_appears_is_flagged_not_hidden(analyzer: ComparisonAnalyzer) -> None:
    baseline = _result(
        [{"category": "Electronics", "revenue": 100.0}], columns=["category", "revenue"]
    )
    comparison = _result(
        [{"category": "Electronics", "revenue": 100.0}, {"category": "New", "revenue": 30.0}],
        columns=["category", "revenue"],
    )

    result = analyzer.compare(baseline, comparison, value_column="revenue", group_column="category")

    by_key = {g.key: g for g in result.groups}
    assert by_key["New"].status == "appeared"
    assert by_key["New"].baseline_value is None
    assert by_key["New"].comparison_value == pytest.approx(30.0)
    assert by_key["New"].change_abs == pytest.approx(30.0)
    assert by_key["New"].change_pct is None  # no baseline to compute a % change from


def test_a_group_that_disappears_is_flagged_not_hidden(analyzer: ComparisonAnalyzer) -> None:
    baseline = _result(
        [{"category": "Electronics", "revenue": 100.0}, {"category": "Gone", "revenue": 20.0}],
        columns=["category", "revenue"],
    )
    comparison = _result(
        [{"category": "Electronics", "revenue": 100.0}], columns=["category", "revenue"]
    )

    result = analyzer.compare(baseline, comparison, value_column="revenue", group_column="category")

    by_key = {g.key: g for g in result.groups}
    assert by_key["Gone"].status == "disappeared"
    assert by_key["Gone"].comparison_value is None
    assert by_key["Gone"].change_abs == pytest.approx(-20.0)


# -- decimal.Decimal values (PostgreSQL NUMERIC/DECIMAL columns) -----------------------
#
# psycopg (PostgreSQL's driver) returns `decimal.Decimal` for `NUMERIC`/`DECIMAL`
# columns; these tests exercise that shape directly, independent of which database
# the rest of the suite happens to run against.


def test_grouped_comparison_with_decimal_values(analyzer: ComparisonAnalyzer) -> None:
    baseline = _result(
        [
            {"category": "Electronics", "revenue": Decimal("100.50")},
            {"category": "Furniture", "revenue": Decimal("50.25")},
        ],
        columns=["category", "revenue"],
    )
    comparison = _result(
        [
            {"category": "Electronics", "revenue": Decimal("80.00")},
            {"category": "Furniture", "revenue": Decimal("60.75")},
        ],
        columns=["category", "revenue"],
    )

    result = analyzer.compare(baseline, comparison, value_column="revenue", group_column="category")

    by_key = {g.key: g for g in result.groups}
    assert by_key["Electronics"].change_abs == pytest.approx(80.0 - 100.5)
    assert by_key["Furniture"].change_abs == pytest.approx(60.75 - 50.25)
    assert result.baseline_total == pytest.approx(150.75)
    assert result.comparison_total == pytest.approx(140.75)


def test_a_negative_decimal_value_is_handled_correctly(analyzer: ComparisonAnalyzer) -> None:
    baseline = _result([{"revenue": Decimal("-25.50")}], columns=["revenue"])
    comparison = _result([{"revenue": Decimal("10.00")}], columns=["revenue"])

    result = analyzer.compare(baseline, comparison, value_column="revenue")

    assert result.baseline_total == pytest.approx(-25.5)
    assert result.total_change_abs == pytest.approx(10.0 - (-25.5))


def test_a_zero_decimal_baseline_gives_none_percentage(analyzer: ComparisonAnalyzer) -> None:
    baseline = _result([{"revenue": Decimal("0.00")}], columns=["revenue"])
    comparison = _result([{"revenue": Decimal("50.00")}], columns=["revenue"])

    result = analyzer.compare(baseline, comparison, value_column="revenue")

    assert result.total_change_pct is None
    assert result.total_change_abs == pytest.approx(50.0)


def test_a_null_among_decimal_values_is_excluded(analyzer: ComparisonAnalyzer) -> None:
    baseline = _result(
        [
            {"category": "Electronics", "revenue": Decimal("100.00")},
            {"category": "Unknown", "revenue": None},
        ],
        columns=["category", "revenue"],
    )
    comparison = _result(
        [{"category": "Electronics", "revenue": Decimal("90.00")}], columns=["category", "revenue"]
    )

    result = analyzer.compare(baseline, comparison, value_column="revenue", group_column="category")

    assert {g.key for g in result.groups} == {"Electronics"}


def test_a_non_finite_decimal_value_is_rejected(analyzer: ComparisonAnalyzer) -> None:
    baseline = _result([{"revenue": Decimal("NaN")}], columns=["revenue"])
    comparison = _result([{"revenue": Decimal("10.00")}], columns=["revenue"])

    with pytest.raises(AnalysisInsufficientDataError, match="non-finite"):
        analyzer.compare(baseline, comparison, value_column="revenue")


def test_ordinary_int_and_float_inputs_still_work_alongside_decimal_support(
    analyzer: ComparisonAnalyzer,
) -> None:
    baseline = _result([{"quantity": 10}], columns=["quantity"])
    comparison = _result([{"quantity": 15.5}], columns=["quantity"])

    result = analyzer.compare(baseline, comparison, value_column="quantity")

    assert result.baseline_total == pytest.approx(10.0)
    assert result.comparison_total == pytest.approx(15.5)
    assert result.total_change_abs == pytest.approx(5.5)


# -- Scalar comparison -----------------------------------------------------------------


def test_scalar_comparison_with_no_group_column(analyzer: ComparisonAnalyzer) -> None:
    baseline = _result([{"revenue": 100.0}], columns=["revenue"])
    comparison = _result([{"revenue": 80.0}], columns=["revenue"])

    result = analyzer.compare(baseline, comparison, value_column="revenue")

    assert result.group_column is None
    assert len(result.groups) == 1
    assert result.groups[0].key == "(all)"
    assert result.total_change_abs == pytest.approx(-20.0)


# -- Zero baseline -----------------------------------------------------------------------


def test_zero_baseline_total_gives_none_percentage(analyzer: ComparisonAnalyzer) -> None:
    baseline = _result([{"revenue": 0.0}], columns=["revenue"])
    comparison = _result([{"revenue": 50.0}], columns=["revenue"])

    result = analyzer.compare(baseline, comparison, value_column="revenue")

    assert result.total_change_pct is None
    assert result.total_change_abs == pytest.approx(50.0)


# -- Duplicate groups, truncation, missing data -------------------------------------------


def test_a_duplicate_group_key_is_rejected(analyzer: ComparisonAnalyzer) -> None:
    baseline = _result(
        [
            {"category": "Electronics", "revenue": 10.0},
            {"category": "Electronics", "revenue": 20.0},
        ],
        columns=["category", "revenue"],
    )
    comparison = _result(
        [{"category": "Electronics", "revenue": 10.0}], columns=["category", "revenue"]
    )
    with pytest.raises(AnalysisIncompatibleError, match="more than once"):
        analyzer.compare(baseline, comparison, value_column="revenue", group_column="category")


def test_a_truncated_side_is_rejected(analyzer: ComparisonAnalyzer) -> None:
    baseline = _result([{"revenue": 1.0}], columns=["revenue"], truncated=True)
    comparison = _result([{"revenue": 1.0}], columns=["revenue"])
    with pytest.raises(AnalysisTruncatedResultError, match="truncated"):
        analyzer.compare(baseline, comparison, value_column="revenue")


def test_an_empty_side_is_rejected(analyzer: ComparisonAnalyzer) -> None:
    baseline = _result([], columns=["revenue"])
    comparison = _result([{"revenue": 1.0}], columns=["revenue"])
    with pytest.raises(AnalysisInsufficientDataError):
        analyzer.compare(baseline, comparison, value_column="revenue")


def test_a_missing_column_is_rejected(analyzer: ComparisonAnalyzer) -> None:
    baseline = _result([{"revenue": 1.0}], columns=["revenue"])
    comparison = _result([{"revenue": 1.0}], columns=["revenue"])
    with pytest.raises(AnalysisInsufficientDataError):
        analyzer.compare(baseline, comparison, value_column="profit")


# -- Determinism --------------------------------------------------------------------------


def test_identical_inputs_produce_identical_output(analyzer: ComparisonAnalyzer) -> None:
    baseline = _result(
        [{"category": "Electronics", "revenue": 100.0}, {"category": "Furniture", "revenue": 50.0}],
        columns=["category", "revenue"],
    )
    comparison = _result(
        [{"category": "Electronics", "revenue": 80.0}, {"category": "Furniture", "revenue": 60.0}],
        columns=["category", "revenue"],
    )
    first = analyzer.compare(baseline, comparison, value_column="revenue", group_column="category")
    second = analyzer.compare(baseline, comparison, value_column="revenue", group_column="category")
    assert first == second


# -- Real seeded data: June vs July 2026 revenue by category -------------------------------


def test_june_vs_july_2026_category_comparison_matches_sql(seeded_engine: Engine) -> None:
    read_only = create_read_only_engine(_url(seeded_engine))

    def _month_by_category(month: str) -> ExecutionResult:
        return execute_read_only(
            "SELECT c.name AS category, SUM(s.revenue) AS revenue "
            "FROM sales s JOIN orders o ON o.order_id = s.order_id "
            "JOIN products p ON p.product_id = s.product_id "
            "JOIN categories c ON c.category_id = p.category_id "
            f"WHERE strftime('%Y-%m', o.order_date) = '{month}' "
            "GROUP BY c.name",
            engine=read_only,
            row_limit=1000,
            timeout_seconds=30.0,
        )

    june = _month_by_category("2026-06")
    july = _month_by_category("2026-07")

    analyzer = ComparisonAnalyzer()
    result = analyzer.compare(june, july, value_column="revenue", group_column="category")

    with seeded_engine.connect() as connection:
        expected_june_total = connection.execute(
            text(
                "SELECT SUM(s.revenue) FROM sales s JOIN orders o ON o.order_id = s.order_id "
                "WHERE strftime('%Y-%m', o.order_date) = '2026-06'"
            )
        ).scalar_one()
        expected_july_total = connection.execute(
            text(
                "SELECT SUM(s.revenue) FROM sales s JOIN orders o ON o.order_id = s.order_id "
                "WHERE strftime('%Y-%m', o.order_date) = '2026-07'"
            )
        ).scalar_one()

    assert result.baseline_total == pytest.approx(float(expected_june_total))
    assert result.comparison_total == pytest.approx(float(expected_july_total))
    # datasets/PATTERNS.md pattern 1: July 2026 is a real decline from June.
    assert result.total_change_abs < 0
