"""Tests for ``KpiCalculator`` (Phase 9, Checkpoint 9A).

Expected values are never hand-typed literals that could drift from the
dataset generator. Instead, each test fetches the raw rows through
``execute_read_only`` (Phase 8, Checkpoint 8E — the same read-only execution
layer ``/api/v1/sql/execute`` uses) and independently computes the expected
answer with the database's own ``SUM``/``AVG``/``COUNT``/``MIN``/``MAX``, so
the two numbers come from the same source of truth by two different routes:
SQL-side aggregation and ``KpiCalculator``'s Python-side aggregation over the
individual rows.
"""

from decimal import Decimal

import pytest
from sqlalchemy import Engine, text

from backend.analysis.errors import AnalysisInsufficientDataError, AnalysisTruncatedResultError
from backend.analysis.kpi import KpiCalculator
from backend.schemas.sql_execution import ExecutionResult
from backend.sql_safety.read_only_engine import create_read_only_engine, execute_read_only


def _url(engine: Engine) -> str:
    return engine.url.render_as_string(hide_password=False)


def _sql_scalar(engine: Engine, sql: str) -> float:
    with engine.connect() as connection:
        value = connection.execute(text(sql)).scalar_one()
    return float(value)


@pytest.fixture
def calculator() -> KpiCalculator:
    return KpiCalculator()


# -- aggregate(): sum / avg / count / min / max, verified against real SQL -----------


def test_sum_matches_sql_sum_of_revenue(seeded_engine: Engine, calculator: KpiCalculator) -> None:
    read_only = create_read_only_engine(_url(seeded_engine))
    result = execute_read_only(
        "SELECT revenue FROM sales", engine=read_only, row_limit=50_000, timeout_seconds=30.0
    )
    assert result.truncated is False

    kpi = calculator.aggregate(result, column="revenue", operation="sum")

    expected = _sql_scalar(seeded_engine, "SELECT SUM(revenue) FROM sales")
    assert kpi.value == pytest.approx(expected)
    assert kpi.row_count == result.row_count
    assert kpi.excluded_row_count == 0


def test_avg_matches_sql_avg_of_profit(seeded_engine: Engine, calculator: KpiCalculator) -> None:
    read_only = create_read_only_engine(_url(seeded_engine))
    result = execute_read_only(
        "SELECT profit FROM sales", engine=read_only, row_limit=50_000, timeout_seconds=30.0
    )

    kpi = calculator.aggregate(result, column="profit", operation="avg")

    expected = _sql_scalar(seeded_engine, "SELECT AVG(profit) FROM sales")
    assert kpi.value == pytest.approx(expected)


def test_count_matches_sql_count_of_sale_id(
    seeded_engine: Engine, calculator: KpiCalculator
) -> None:
    read_only = create_read_only_engine(_url(seeded_engine))
    result = execute_read_only(
        "SELECT sale_id FROM sales", engine=read_only, row_limit=50_000, timeout_seconds=30.0
    )

    kpi = calculator.aggregate(result, column="sale_id", operation="count")

    expected = _sql_scalar(seeded_engine, "SELECT COUNT(sale_id) FROM sales")
    assert kpi.value == pytest.approx(expected)


def test_min_and_max_match_sql_min_and_max_of_revenue(
    seeded_engine: Engine, calculator: KpiCalculator
) -> None:
    read_only = create_read_only_engine(_url(seeded_engine))
    result = execute_read_only(
        "SELECT revenue FROM sales", engine=read_only, row_limit=50_000, timeout_seconds=30.0
    )

    min_kpi = calculator.aggregate(result, column="revenue", operation="min")
    max_kpi = calculator.aggregate(result, column="revenue", operation="max")

    assert min_kpi.value == pytest.approx(
        _sql_scalar(seeded_engine, "SELECT MIN(revenue) FROM sales")
    )
    assert max_kpi.value == pytest.approx(
        _sql_scalar(seeded_engine, "SELECT MAX(revenue) FROM sales")
    )


def test_sum_on_a_grouped_result_matches_sql_group_by(
    seeded_engine: Engine, calculator: KpiCalculator
) -> None:
    """Also exercises the shape AnalysisService will actually hand KpiCalculator most
    often: a small, already-aggregated GROUP BY result, not raw order lines."""
    read_only = create_read_only_engine(_url(seeded_engine))
    result = execute_read_only(
        "SELECT c.name AS category, SUM(s.revenue) AS category_revenue "
        "FROM sales s JOIN products p ON p.product_id = s.product_id "
        "JOIN categories c ON c.category_id = p.category_id "
        "GROUP BY c.name",
        engine=read_only,
        row_limit=1000,
        timeout_seconds=30.0,
    )
    assert result.truncated is False
    assert len(result.rows) == 6  # six categories, per datasets/DATA_DICTIONARY.md

    kpi = calculator.aggregate(result, column="category_revenue", operation="sum")

    expected = _sql_scalar(seeded_engine, "SELECT SUM(revenue) FROM sales")
    assert kpi.value == pytest.approx(expected)
    assert kpi.row_count == 6


# -- ratio(): profit margin and return rate, verified against real SQL ----------------


def test_ratio_computes_overall_profit_margin(
    seeded_engine: Engine, calculator: KpiCalculator
) -> None:
    read_only = create_read_only_engine(_url(seeded_engine))
    result = execute_read_only(
        "SELECT profit, revenue FROM sales",
        engine=read_only,
        row_limit=50_000,
        timeout_seconds=30.0,
    )

    kpi = calculator.ratio(result, numerator_column="profit", denominator_column="revenue")

    expected_profit = _sql_scalar(seeded_engine, "SELECT SUM(profit) FROM sales")
    expected_revenue = _sql_scalar(seeded_engine, "SELECT SUM(revenue) FROM sales")
    assert kpi.operation == "ratio"
    assert kpi.column == "profit/revenue"
    assert kpi.value == pytest.approx(expected_profit / expected_revenue)
    # Roughly matches the ~21% overall margin documented as ground truth in
    # datasets/PATTERNS.md (pattern 8), within a generous tolerance.
    assert 0.15 < kpi.value < 0.30


def test_ratio_computes_return_rate(seeded_engine: Engine, calculator: KpiCalculator) -> None:
    read_only = create_read_only_engine(_url(seeded_engine))
    sales = execute_read_only(
        "SELECT COUNT(*) AS sale_lines FROM sales",
        engine=read_only,
        row_limit=10,
        timeout_seconds=30.0,
    )
    returns = execute_read_only(
        "SELECT COUNT(*) AS return_lines FROM returns",
        engine=read_only,
        row_limit=10,
        timeout_seconds=30.0,
    )
    combined = ExecutionResult(
        columns=["return_lines", "sale_lines"],
        rows=[
            {
                "return_lines": returns.rows[0]["return_lines"],
                "sale_lines": sales.rows[0]["sale_lines"],
            }
        ],
        row_count=1,
        truncated=False,
        elapsed_ms=0.0,
    )

    kpi = calculator.ratio(
        combined, numerator_column="return_lines", denominator_column="sale_lines"
    )

    # datasets/PATTERNS.md pattern 9: "about 6% of lines are returned".
    assert 0.03 < kpi.value < 0.10


# -- Truncation is always rejected, regardless of apparent shape ---------------------


def test_aggregate_rejects_a_truncated_result(calculator: KpiCalculator) -> None:
    truncated = ExecutionResult(
        columns=["revenue"],
        rows=[{"revenue": 1.0}],
        row_count=1,
        truncated=True,
        elapsed_ms=0.0,
    )
    with pytest.raises(AnalysisTruncatedResultError):
        calculator.aggregate(truncated, column="revenue", operation="sum")


def test_ratio_rejects_a_truncated_result(calculator: KpiCalculator) -> None:
    truncated = ExecutionResult(
        columns=["profit", "revenue"],
        rows=[{"profit": 1.0, "revenue": 10.0}],
        row_count=1,
        truncated=True,
        elapsed_ms=0.0,
    )
    with pytest.raises(AnalysisTruncatedResultError):
        calculator.ratio(truncated, numerator_column="profit", denominator_column="revenue")


# -- Empty results, missing columns, zero denominators, bad values -------------------


def test_aggregate_rejects_an_empty_result(calculator: KpiCalculator) -> None:
    empty = ExecutionResult(
        columns=["revenue"], rows=[], row_count=0, truncated=False, elapsed_ms=0.0
    )
    with pytest.raises(AnalysisInsufficientDataError):
        calculator.aggregate(empty, column="revenue", operation="sum")


def test_aggregate_rejects_a_missing_column(calculator: KpiCalculator) -> None:
    result = ExecutionResult(
        columns=["revenue"], rows=[{"revenue": 1.0}], row_count=1, truncated=False, elapsed_ms=0.0
    )
    with pytest.raises(AnalysisInsufficientDataError):
        calculator.aggregate(result, column="profit", operation="sum")


def test_aggregate_rejects_a_column_of_all_nulls(calculator: KpiCalculator) -> None:
    result = ExecutionResult(
        columns=["revenue"],
        rows=[{"revenue": None}, {"revenue": None}],
        row_count=2,
        truncated=False,
        elapsed_ms=0.0,
    )
    with pytest.raises(AnalysisInsufficientDataError):
        calculator.aggregate(result, column="revenue", operation="sum")


def test_ratio_rejects_a_zero_denominator(calculator: KpiCalculator) -> None:
    result = ExecutionResult(
        columns=["profit", "revenue"],
        rows=[{"profit": 5.0, "revenue": 0.0}, {"profit": -5.0, "revenue": 0.0}],
        row_count=2,
        truncated=False,
        elapsed_ms=0.0,
    )
    with pytest.raises(AnalysisInsufficientDataError, match="zero"):
        calculator.ratio(result, numerator_column="profit", denominator_column="revenue")


def test_aggregate_rejects_non_finite_values(calculator: KpiCalculator) -> None:
    result = ExecutionResult(
        columns=["revenue"],
        rows=[{"revenue": float("nan")}],
        row_count=1,
        truncated=False,
        elapsed_ms=0.0,
    )
    with pytest.raises(AnalysisInsufficientDataError):
        calculator.aggregate(result, column="revenue", operation="sum")


def test_aggregate_excludes_nulls_rather_than_treating_them_as_zero(
    calculator: KpiCalculator,
) -> None:
    result = ExecutionResult(
        columns=["revenue"],
        rows=[{"revenue": 10.0}, {"revenue": None}, {"revenue": 20.0}],
        row_count=3,
        truncated=False,
        elapsed_ms=0.0,
    )
    kpi = calculator.aggregate(result, column="revenue", operation="sum")
    assert kpi.value == pytest.approx(30.0)
    assert kpi.row_count == 2
    assert kpi.excluded_row_count == 1


def test_aggregate_rejects_ratio_as_an_operation(calculator: KpiCalculator) -> None:
    result = ExecutionResult(
        columns=["revenue"], rows=[{"revenue": 1.0}], row_count=1, truncated=False, elapsed_ms=0.0
    )
    with pytest.raises(AnalysisInsufficientDataError):
        calculator.aggregate(result, column="revenue", operation="ratio")


# -- decimal.Decimal values (PostgreSQL NUMERIC/DECIMAL columns) -----------------------
#
# The read-only execution pipeline runs already-validated SQL as raw driver text
# (`backend.sql_safety.read_only_engine`), so a numeric column's Python type is
# whatever the configured database driver returns for it: psycopg (PostgreSQL)
# returns `decimal.Decimal` for `NUMERIC`/`DECIMAL` columns, while SQLite's driver
# returns a plain `float`. These tests construct `ExecutionResult`s with real
# `Decimal` instances directly, independent of any specific running database, so
# they exercise the PostgreSQL-shaped code path even where the test suite runs
# entirely against SQLite.


def test_aggregate_sum_over_positive_negative_and_zero_decimals(
    calculator: KpiCalculator,
) -> None:
    result = ExecutionResult(
        columns=["profit"],
        rows=[
            {"profit": Decimal("6065800.28")},
            {"profit": Decimal("-1234.56")},
            {"profit": Decimal("0")},
        ],
        row_count=3,
        truncated=False,
        elapsed_ms=0.0,
    )
    kpi = calculator.aggregate(result, column="profit", operation="sum")
    assert kpi.value == pytest.approx(6065800.28 - 1234.56)
    assert kpi.row_count == 3
    assert kpi.excluded_row_count == 0


def test_aggregate_avg_over_decimal_values(calculator: KpiCalculator) -> None:
    result = ExecutionResult(
        columns=["revenue"],
        rows=[{"revenue": Decimal("10.50")}, {"revenue": Decimal("20.25")}],
        row_count=2,
        truncated=False,
        elapsed_ms=0.0,
    )
    kpi = calculator.aggregate(result, column="revenue", operation="avg")
    assert kpi.value == pytest.approx(15.375)


def test_aggregate_min_and_max_over_decimal_values(calculator: KpiCalculator) -> None:
    result = ExecutionResult(
        columns=["revenue"],
        rows=[{"revenue": Decimal("5.00")}, {"revenue": Decimal("-3.50")}],
        row_count=2,
        truncated=False,
        elapsed_ms=0.0,
    )
    assert calculator.aggregate(result, column="revenue", operation="min").value == pytest.approx(
        -3.5
    )
    assert calculator.aggregate(result, column="revenue", operation="max").value == pytest.approx(
        5.0
    )


def test_aggregate_excludes_null_among_decimal_values() -> None:
    calculator = KpiCalculator()
    result = ExecutionResult(
        columns=["revenue"],
        rows=[{"revenue": Decimal("10.00")}, {"revenue": None}, {"revenue": Decimal("20.00")}],
        row_count=3,
        truncated=False,
        elapsed_ms=0.0,
    )
    kpi = calculator.aggregate(result, column="revenue", operation="sum")
    assert kpi.value == pytest.approx(30.0)
    assert kpi.row_count == 2
    assert kpi.excluded_row_count == 1


def test_ratio_computes_correctly_over_decimal_numerator_and_denominator(
    calculator: KpiCalculator,
) -> None:
    result = ExecutionResult(
        columns=["profit", "revenue"],
        rows=[
            {"profit": Decimal("25.00"), "revenue": Decimal("100.00")},
            {"profit": Decimal("25.00"), "revenue": Decimal("100.00")},
        ],
        row_count=2,
        truncated=False,
        elapsed_ms=0.0,
    )
    kpi = calculator.ratio(result, numerator_column="profit", denominator_column="revenue")
    assert kpi.value == pytest.approx(0.25)


def test_aggregate_rejects_a_decimal_nan(calculator: KpiCalculator) -> None:
    result = ExecutionResult(
        columns=["revenue"],
        rows=[{"revenue": Decimal("NaN")}],
        row_count=1,
        truncated=False,
        elapsed_ms=0.0,
    )
    with pytest.raises(AnalysisInsufficientDataError, match="non-finite"):
        calculator.aggregate(result, column="revenue", operation="sum")
