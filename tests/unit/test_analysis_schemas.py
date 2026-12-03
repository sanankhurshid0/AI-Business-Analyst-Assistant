"""Tests for the Phase 9, Checkpoint 9A analysis schemas."""

import pytest
from pydantic import ValidationError

from backend.schemas.analysis import KpiResult


def test_kpi_result_accepts_a_known_operation() -> None:
    result = KpiResult(operation="sum", column="revenue", value=1234.56, row_count=10)
    assert result.operation == "sum"
    assert result.column == "revenue"
    assert result.value == 1234.56
    assert result.row_count == 10
    assert result.excluded_row_count == 0


def test_kpi_result_rejects_an_unknown_operation() -> None:
    with pytest.raises(ValidationError):
        KpiResult(operation="median", column="revenue", value=1.0, row_count=1)  # type: ignore[arg-type]


def test_kpi_result_rejects_a_negative_row_count() -> None:
    with pytest.raises(ValidationError):
        KpiResult(operation="count", column="revenue", value=0.0, row_count=-1)


def test_kpi_result_rejects_a_negative_excluded_row_count() -> None:
    with pytest.raises(ValidationError):
        KpiResult(operation="sum", column="revenue", value=1.0, row_count=1, excluded_row_count=-1)


def test_kpi_result_ratio_column_is_the_conventional_slash_form() -> None:
    result = KpiResult(operation="ratio", column="profit/revenue", value=0.21, row_count=100)
    assert result.column == "profit/revenue"
