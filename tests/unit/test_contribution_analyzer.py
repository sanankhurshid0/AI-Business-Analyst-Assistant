"""Tests for ``ContributionAnalyzer`` (Phase 9, Checkpoint 9C).

The real-data test reproduces ``datasets/PATTERNS.md`` pattern 1 (Electronics
and West explain most of the July 2026 revenue decline) directly from the
seeded database, asserting only the documented approximate shares — the
analyzer itself never hard-codes the pattern.
"""

from decimal import Decimal

import pytest
from sqlalchemy import Engine

from backend.analysis.contribution import ContributionAnalyzer
from backend.analysis.errors import AnalysisIncompatibleError
from backend.schemas.sql_execution import ExecutionResult
from backend.sql_safety.read_only_engine import create_read_only_engine, execute_read_only


def _url(engine: Engine) -> str:
    return engine.url.render_as_string(hide_password=False)


def _result(rows: list[dict[str, object]], *, columns: list[str]) -> ExecutionResult:
    return ExecutionResult(
        columns=columns, rows=rows, row_count=len(rows), truncated=False, elapsed_ms=1.0
    )


@pytest.fixture
def analyzer() -> ContributionAnalyzer:
    return ContributionAnalyzer()


# -- Hand-computed contributions, sum to 100% -------------------------------------------


def test_contributions_sum_to_the_total_change(analyzer: ContributionAnalyzer) -> None:
    baseline = _result(
        [
            {"category": "Electronics", "revenue": 100.0},
            {"category": "Furniture", "revenue": 50.0},
            {"category": "Clothing", "revenue": 30.0},
        ],
        columns=["category", "revenue"],
    )
    comparison = _result(
        [
            {"category": "Electronics", "revenue": 60.0},
            {"category": "Furniture", "revenue": 55.0},
            {"category": "Clothing", "revenue": 25.0},
        ],
        columns=["category", "revenue"],
    )

    result = analyzer.analyze(baseline, comparison, value_column="revenue", group_column="category")

    assert result.total_change_abs == pytest.approx(-40.0)
    assert sum(c.change_abs for c in result.contributions) == pytest.approx(result.total_change_abs)
    assert sum(c.contribution_pct for c in result.contributions) == pytest.approx(1.0)


def test_contributions_are_sorted_by_magnitude_descending(analyzer: ContributionAnalyzer) -> None:
    baseline = _result(
        [{"category": "A", "revenue": 100.0}, {"category": "B", "revenue": 100.0}],
        columns=["category", "revenue"],
    )
    comparison = _result(
        [{"category": "A", "revenue": 95.0}, {"category": "B", "revenue": 50.0}],
        columns=["category", "revenue"],
    )

    result = analyzer.analyze(baseline, comparison, value_column="revenue", group_column="category")

    assert [c.key for c in result.contributions] == ["B", "A"]


def test_the_dominant_contributor_explains_most_of_the_decline(
    analyzer: ContributionAnalyzer,
) -> None:
    baseline = _result(
        [{"category": "Electronics", "revenue": 200.0}, {"category": "Furniture", "revenue": 50.0}],
        columns=["category", "revenue"],
    )
    comparison = _result(
        [{"category": "Electronics", "revenue": 120.0}, {"category": "Furniture", "revenue": 45.0}],
        columns=["category", "revenue"],
    )

    result = analyzer.analyze(baseline, comparison, value_column="revenue", group_column="category")

    top = result.contributions[0]
    assert top.key == "Electronics"
    assert top.contribution_pct > 0.8


# -- Zero net change: contributions still reported, flagged as undefined share -----------


def test_zero_net_change_flags_contributions_as_undefined(analyzer: ContributionAnalyzer) -> None:
    baseline = _result(
        [{"category": "A", "revenue": 100.0}, {"category": "B", "revenue": 50.0}],
        columns=["category", "revenue"],
    )
    comparison = _result(
        [{"category": "A", "revenue": 80.0}, {"category": "B", "revenue": 70.0}],
        columns=["category", "revenue"],
    )

    result = analyzer.analyze(baseline, comparison, value_column="revenue", group_column="category")

    assert result.total_change_abs == pytest.approx(0.0)
    assert result.contributions_defined is False
    assert all(c.contribution_pct == 0.0 for c in result.contributions)
    # The raw changes are still reported, offsetting each other.
    assert {c.key: c.change_abs for c in result.contributions} == {
        "A": pytest.approx(-20.0),
        "B": pytest.approx(20.0),
    }


# -- decimal.Decimal values (PostgreSQL NUMERIC/DECIMAL columns) -----------------------
#
# ContributionAnalyzer reuses ComparisonAnalyzer rather than re-implementing numeric
# extraction (see the module docstring), so this is primarily an end-to-end check that
# the composition still works correctly when the underlying values are `Decimal` --
# the type psycopg (PostgreSQL's driver) returns for `NUMERIC`/`DECIMAL` columns.


def test_contributions_sum_correctly_with_decimal_values(analyzer: ContributionAnalyzer) -> None:
    baseline = _result(
        [
            {"category": "Electronics", "revenue": Decimal("200.00")},
            {"category": "Furniture", "revenue": Decimal("50.00")},
        ],
        columns=["category", "revenue"],
    )
    comparison = _result(
        [
            {"category": "Electronics", "revenue": Decimal("120.00")},
            {"category": "Furniture", "revenue": Decimal("45.00")},
        ],
        columns=["category", "revenue"],
    )

    result = analyzer.analyze(baseline, comparison, value_column="revenue", group_column="category")

    assert result.total_change_abs == pytest.approx(-85.0)
    assert sum(c.change_abs for c in result.contributions) == pytest.approx(result.total_change_abs)
    top = result.contributions[0]
    assert top.key == "Electronics"
    assert top.contribution_pct > 0.8


# -- Missing (NULL) values are excluded, not treated as a zero contribution ---------------


def test_a_null_value_excludes_that_groups_row_rather_than_treating_it_as_zero(
    analyzer: ContributionAnalyzer,
) -> None:
    baseline = _result(
        [{"category": "A", "revenue": 100.0}, {"category": "B", "revenue": None}],
        columns=["category", "revenue"],
    )
    comparison = _result(
        [{"category": "A", "revenue": 80.0}, {"category": "B", "revenue": 50.0}],
        columns=["category", "revenue"],
    )

    result = analyzer.analyze(baseline, comparison, value_column="revenue", group_column="category")

    by_key = {c.key: c for c in result.contributions}
    # B's baseline was NULL (excluded), not 0.0, so it is reported as "appeared",
    # not as a present_in_both group with a $50 increase from a false zero.
    assert by_key["B"].status == "appeared"
    assert by_key["B"].change_abs == pytest.approx(50.0)


# -- group_column is required ---------------------------------------------------------------


def test_missing_group_column_is_rejected(analyzer: ContributionAnalyzer) -> None:
    baseline = _result([{"revenue": 1.0}], columns=["revenue"])
    comparison = _result([{"revenue": 2.0}], columns=["revenue"])
    with pytest.raises(AnalysisIncompatibleError, match="group_column"):
        analyzer.analyze(baseline, comparison, value_column="revenue", group_column="")


# -- Determinism --------------------------------------------------------------------------


def test_identical_inputs_produce_identical_output(analyzer: ContributionAnalyzer) -> None:
    baseline = _result(
        [{"category": "A", "revenue": 100.0}, {"category": "B", "revenue": 50.0}],
        columns=["category", "revenue"],
    )
    comparison = _result(
        [{"category": "A", "revenue": 60.0}, {"category": "B", "revenue": 55.0}],
        columns=["category", "revenue"],
    )
    first = analyzer.analyze(baseline, comparison, value_column="revenue", group_column="category")
    second = analyzer.analyze(baseline, comparison, value_column="revenue", group_column="category")
    assert first == second


# -- Real seeded data: July 2026 dip explained by category and region -------------------


def _month_grouped(
    engine: Engine, month: str, group_sql: str, group_column: str
) -> ExecutionResult:
    read_only = create_read_only_engine(_url(engine))
    return execute_read_only(
        f"SELECT {group_sql} AS {group_column}, SUM(s.revenue) AS revenue "
        "FROM sales s JOIN orders o ON o.order_id = s.order_id "
        "JOIN products p ON p.product_id = s.product_id "
        "JOIN categories c ON c.category_id = p.category_id "
        "JOIN customers cu ON cu.customer_id = o.customer_id "
        "JOIN regions r ON r.region_id = cu.region_id "
        f"WHERE strftime('%Y-%m', o.order_date) = '{month}' "
        f"GROUP BY {group_sql}",
        engine=read_only,
        row_limit=1000,
        timeout_seconds=30.0,
    )


def test_july_2026_decline_is_explained_mostly_by_electronics(seeded_engine: Engine) -> None:
    june = _month_grouped(seeded_engine, "2026-06", "c.name", "category")
    july = _month_grouped(seeded_engine, "2026-07", "c.name", "category")

    analyzer = ContributionAnalyzer()
    result = analyzer.analyze(june, july, value_column="revenue", group_column="category")

    assert result.total_change_abs < 0
    top = result.contributions[0]
    assert top.key == "Electronics"
    # datasets/PATTERNS.md: "Electronics accounts for about 76% of the drop" —
    # assert a generous band around that, not the exact documented figure.
    assert top.contribution_pct > 0.4


def test_july_2026_decline_is_explained_partly_by_west_region(seeded_engine: Engine) -> None:
    june = _month_grouped(seeded_engine, "2026-06", "r.name", "region")
    july = _month_grouped(seeded_engine, "2026-07", "r.name", "region")

    analyzer = ContributionAnalyzer()
    result = analyzer.analyze(june, july, value_column="revenue", group_column="region")

    assert result.total_change_abs < 0
    top = result.contributions[0]
    assert top.key == "West"
    # datasets/PATTERNS.md: "the West region for about 56%".
    assert top.contribution_pct > 0.3
