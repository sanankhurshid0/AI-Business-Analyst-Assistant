"""Tests for the deterministic preconditions in ``backend.analysis.validation``."""

import math
from decimal import Decimal

import pytest

from backend.analysis.errors import AnalysisInsufficientDataError, AnalysisTruncatedResultError
from backend.analysis.validation import (
    extract_numeric_column,
    extract_numeric_value,
    require_column,
    require_min_rows,
    require_non_empty,
    require_not_truncated,
)
from backend.schemas.sql_execution import ExecutionResult


def _result(
    rows: list[dict[str, object]], *, columns: list[str], truncated: bool = False
) -> ExecutionResult:
    return ExecutionResult(
        columns=columns, rows=rows, row_count=len(rows), truncated=truncated, elapsed_ms=1.0
    )


# -- require_not_truncated -----------------------------------------------------------


def test_require_not_truncated_accepts_a_complete_result() -> None:
    require_not_truncated(_result([{"revenue": 1.0}], columns=["revenue"]))


def test_require_not_truncated_rejects_a_truncated_result() -> None:
    with pytest.raises(AnalysisTruncatedResultError):
        require_not_truncated(_result([{"revenue": 1.0}], columns=["revenue"], truncated=True))


# -- require_non_empty ----------------------------------------------------------------


def test_require_non_empty_accepts_a_populated_result() -> None:
    require_non_empty(_result([{"revenue": 1.0}], columns=["revenue"]))


def test_require_non_empty_rejects_an_empty_result() -> None:
    with pytest.raises(AnalysisInsufficientDataError):
        require_non_empty(_result([], columns=["revenue"]))


# -- require_column --------------------------------------------------------------------


def test_require_column_accepts_a_present_column() -> None:
    require_column(_result([{"revenue": 1.0}], columns=["revenue"]), "revenue")


def test_require_column_rejects_a_missing_column() -> None:
    with pytest.raises(AnalysisInsufficientDataError):
        require_column(_result([{"revenue": 1.0}], columns=["revenue"]), "profit")


# -- require_min_rows -------------------------------------------------------------------


def test_require_min_rows_accepts_enough_rows() -> None:
    result = _result([{"x": 1}, {"x": 2}, {"x": 3}], columns=["x"])
    require_min_rows(result, 3, purpose="Trend analysis")


def test_require_min_rows_rejects_too_few_rows() -> None:
    result = _result([{"x": 1}], columns=["x"])
    with pytest.raises(AnalysisInsufficientDataError, match="Trend analysis"):
        require_min_rows(result, 3, purpose="Trend analysis")


# -- extract_numeric_column -------------------------------------------------------------


def test_extract_numeric_column_returns_all_values_when_none_are_null() -> None:
    result = _result([{"revenue": 10.0}, {"revenue": 20.5}], columns=["revenue"])
    values, excluded = extract_numeric_column(result, "revenue")
    assert values == [10.0, 20.5]
    assert excluded == 0


def test_extract_numeric_column_excludes_null_values_without_treating_them_as_zero() -> None:
    result = _result([{"revenue": 10.0}, {"revenue": None}, {"revenue": 30.0}], columns=["revenue"])
    values, excluded = extract_numeric_column(result, "revenue")
    assert values == [10.0, 30.0]
    assert excluded == 1


def test_extract_numeric_column_accepts_integers() -> None:
    result = _result([{"quantity": 3}, {"quantity": 7}], columns=["quantity"])
    values, excluded = extract_numeric_column(result, "quantity")
    assert values == [3.0, 7.0]
    assert excluded == 0


def test_extract_numeric_column_rejects_a_non_numeric_value() -> None:
    result = _result([{"revenue": "not a number"}], columns=["revenue"])
    with pytest.raises(AnalysisInsufficientDataError, match="non-numeric"):
        extract_numeric_column(result, "revenue")


def test_extract_numeric_column_rejects_a_boolean_value() -> None:
    # bool is a subclass of int in Python, so it must be excluded explicitly
    # rather than silently accepted as 0.0/1.0.
    result = _result([{"flag": True}], columns=["flag"])
    with pytest.raises(AnalysisInsufficientDataError, match="non-numeric"):
        extract_numeric_column(result, "flag")


def test_extract_numeric_column_rejects_nan() -> None:
    result = _result([{"revenue": math.nan}], columns=["revenue"])
    with pytest.raises(AnalysisInsufficientDataError, match="non-finite"):
        extract_numeric_column(result, "revenue")


def test_extract_numeric_column_rejects_infinity() -> None:
    result = _result([{"revenue": math.inf}], columns=["revenue"])
    with pytest.raises(AnalysisInsufficientDataError, match="non-finite"):
        extract_numeric_column(result, "revenue")


# -- extract_numeric_column: decimal.Decimal (PostgreSQL NUMERIC/DECIMAL columns) ------
#
# psycopg (the PostgreSQL driver) returns `decimal.Decimal` for `NUMERIC`/`DECIMAL`
# columns by default; SQLite's driver returns a plain `float` for the same kind of
# column, so this path was never exercised by the rest of the (SQLite-backed) suite
# until it was exercised against a real PostgreSQL database (Phase 11H).


def test_extract_numeric_column_accepts_a_positive_decimal() -> None:
    result = _result([{"revenue": Decimal("6065800.28")}], columns=["revenue"])
    values, excluded = extract_numeric_column(result, "revenue")
    assert values == [6065800.28]
    assert excluded == 0


def test_extract_numeric_column_accepts_a_negative_decimal() -> None:
    result = _result([{"profit": Decimal("-1234.56")}], columns=["profit"])
    values, excluded = extract_numeric_column(result, "profit")
    assert values == [-1234.56]
    assert excluded == 0


def test_extract_numeric_column_accepts_a_zero_decimal() -> None:
    result = _result([{"profit": Decimal("0")}, {"profit": Decimal("0.00")}], columns=["profit"])
    values, excluded = extract_numeric_column(result, "profit")
    assert values == [0.0, 0.0]
    assert excluded == 0


def test_extract_numeric_column_excludes_null_among_decimal_values() -> None:
    result = _result(
        [{"revenue": Decimal("100.00")}, {"revenue": None}, {"revenue": Decimal("50.50")}],
        columns=["revenue"],
    )
    values, excluded = extract_numeric_column(result, "revenue")
    assert values == [100.0, 50.5]
    assert excluded == 1


def test_extract_numeric_column_rejects_a_non_finite_decimal() -> None:
    # Decimal supports its own NaN/Infinity values, distinct from math.nan/math.inf,
    # and they must be rejected the same way a float NaN/infinity already is.
    result = _result([{"revenue": Decimal("NaN")}], columns=["revenue"])
    with pytest.raises(AnalysisInsufficientDataError, match="non-finite"):
        extract_numeric_column(result, "revenue")


def test_extract_numeric_column_mixed_ints_floats_and_decimals_in_one_column() -> None:
    # A single database column returns one consistent Python type in practice, but the
    # shared helper accepting all three types independently is still verified directly.
    result = _result(
        [{"v": 10}, {"v": 20.5}, {"v": Decimal("30.25")}],
        columns=["v"],
    )
    values, excluded = extract_numeric_column(result, "v")
    assert values == [10.0, 20.5, 30.25]
    assert excluded == 0


# -- extract_numeric_value (shared by trend/comparison/outliers extraction too) --------


def test_extract_numeric_value_returns_none_for_null() -> None:
    assert extract_numeric_value(None, column="revenue", purpose="a test") is None


def test_extract_numeric_value_converts_decimal_to_float() -> None:
    value = extract_numeric_value(Decimal("42.42"), column="revenue", purpose="a test")
    assert value == 42.42
    assert isinstance(value, float)


def test_extract_numeric_value_rejects_a_string() -> None:
    with pytest.raises(AnalysisInsufficientDataError, match="non-numeric"):
        extract_numeric_value("42", column="revenue", purpose="a test")
