"""Unit tests for the QuerySpec and QueryFilter schemas."""

import pytest
from pydantic import ValidationError

from backend.schemas.query_spec import QueryFilter, QuerySpec


def test_defaults_are_empty_and_the_question_type_defaults_to_lookup() -> None:
    spec = QuerySpec(metric="revenue")

    assert spec.dimensions == []
    assert spec.filters == []
    assert spec.time_range is None
    assert spec.question_type == "lookup"
    assert spec.assumptions == []


def test_a_filter_defaults_to_equality() -> None:
    filt = QueryFilter(field="category", value="Electronics")

    assert filt.operator == "="


def test_an_unknown_question_type_is_rejected() -> None:
    with pytest.raises(ValidationError):
        QuerySpec(metric="revenue", question_type="guess")  # type: ignore[arg-type]


def test_an_unknown_operator_is_rejected() -> None:
    with pytest.raises(ValidationError):
        QueryFilter(field="category", operator="~=", value="Electronics")  # type: ignore[arg-type]


def test_round_trips_through_json() -> None:
    spec = QuerySpec(
        metric="revenue",
        dimensions=["month"],
        filters=[QueryFilter(field="category", value="Electronics")],
        time_range="July 2026",
        question_type="trend",
        assumptions=["Assumed the most recent July"],
    )

    restored = QuerySpec.model_validate_json(spec.model_dump_json())

    assert restored == spec

def test_multiple_metrics_can_be_specified() -> None:
    spec = QuerySpec(
        metric="revenue",
        metrics=["revenue", "profit", "profit_margin"],
    )

    assert spec.metric == "revenue"
    assert spec.metrics == ["revenue", "profit", "profit_margin"]
