"""Tests for ``backend.visualization.build_chart`` (Phase 10).

Every test constructs the analyzer result types directly (``KpiResult``,
``TrendResult``, ``ComparisonResult``, ``RootCauseResult``) with known values
and asserts the exact ``ChartSpec`` the builder produces from them, or the
exact reason string when it declines to build one — never a general "it
didn't crash" assertion. This mirrors the rest of the Phase 9/Post-9D test
suite: expected outputs are computed independently of the implementation
being tested, not copied from its own behavior.
"""

import pytest

from backend.analysis.comparison import ComparisonGroup, ComparisonResult
from backend.analysis.root_cause import RootCauseFinding, RootCauseResult, SupportingQuery
from backend.analysis.trend import TrendPoint, TrendResult
from backend.schemas.analysis import KpiResult
from backend.schemas.analysis_response import AnalysisResult
from backend.schemas.chart import ChartPoint, ChartSpec
from backend.schemas.sql_execution import ExecutionResult
from backend.visualization import build_chart

# -- kpi -----------------------------------------------------------------------------------


def test_kpi_builds_a_number_chart() -> None:
    kpi = KpiResult(operation="sum", column="revenue", value=6065800.28, row_count=27386)
    analysis = AnalysisResult(kind="kpi", kpi=kpi)

    chart, reason = build_chart(analysis)

    assert reason is None
    assert chart == ChartSpec(
        chart_type="number",
        title="sum of revenue",
        metric_label="revenue",
        value=6065800.28,
    )


def test_kpi_with_no_kpi_result_produces_no_chart() -> None:
    analysis = AnalysisResult(kind="kpi", kpi=None)

    chart, reason = build_chart(analysis)

    assert chart is None
    assert reason == "No KPI result was available to chart."


# -- trend ---------------------------------------------------------------------------------


def test_trend_builds_a_line_chart_with_one_point_per_period() -> None:
    trend = TrendResult(
        period_column="month",
        value_column="revenue",
        points=[
            TrendPoint(period="2026-06", value=338975.67),
            TrendPoint(period="2026-07", value=256884.93, change_abs=-82090.74, direction="down"),
        ],
        overall_change_abs=-82090.74,
        overall_change_pct=-0.2421,
        row_count=2,
    )
    analysis = AnalysisResult(kind="trend", trend=trend)

    chart, reason = build_chart(analysis)

    assert reason is None
    assert chart == ChartSpec(
        chart_type="line",
        title="revenue by month",
        metric_label="revenue",
        x_label="month",
        y_label="revenue",
        points=[
            ChartPoint(label="2026-06", value=338975.67),
            ChartPoint(label="2026-07", value=256884.93),
        ],
    )


def test_trend_with_fewer_than_two_points_produces_no_chart() -> None:
    # TrendAnalyzer itself never returns fewer than 2 points (it raises
    # AnalysisInsufficientDataError first), but the builder must not assume
    # that invariant blindly - it is tested directly here.
    trend = TrendResult(
        period_column="month",
        value_column="revenue",
        points=[TrendPoint(period="2026-06", value=338975.67)],
        overall_change_abs=0.0,
        row_count=1,
    )
    analysis = AnalysisResult(kind="trend", trend=trend)

    chart, reason = build_chart(analysis)

    assert chart is None
    assert reason is not None and "at least 2" in reason


def test_trend_with_no_trend_result_produces_no_chart() -> None:
    analysis = AnalysisResult(kind="trend", trend=None)

    chart, reason = build_chart(analysis)

    assert chart is None
    assert reason == "No trend result was available to chart."


# -- comparison (scalar: the shape AnalysisService's comparison branch always produces) ----


def test_scalar_comparison_builds_a_two_bar_chart() -> None:
    comparison = ComparisonResult(
        value_column="revenue",
        group_column=None,
        groups=[
            ComparisonGroup(
                key="(all)",
                status="present_in_both",
                baseline_value=338975.67,
                comparison_value=256884.93,
                change_abs=-82090.74,
            )
        ],
        baseline_total=338975.67,
        comparison_total=256884.93,
        total_change_abs=-82090.74,
    )
    analysis = AnalysisResult(kind="comparison", comparison=comparison)

    chart, reason = build_chart(analysis)

    assert reason is None
    assert chart == ChartSpec(
        chart_type="bar",
        title="revenue: baseline vs. comparison",
        metric_label="revenue",
        y_label="revenue",
        points=[
            ChartPoint(label="Baseline", value=338975.67),
            ChartPoint(label="Comparison", value=256884.93),
        ],
    )


def test_scalar_comparison_with_a_missing_side_produces_no_chart() -> None:
    comparison = ComparisonResult(
        value_column="revenue",
        group_column=None,
        groups=[
            ComparisonGroup(
                key="(all)",
                status="disappeared",
                baseline_value=338975.67,
                comparison_value=None,
                change_abs=-338975.67,
            )
        ],
        baseline_total=338975.67,
        comparison_total=0.0,
        total_change_abs=-338975.67,
    )
    analysis = AnalysisResult(kind="comparison", comparison=comparison)

    chart, reason = build_chart(analysis)

    assert chart is None
    assert reason is not None and "missing a value" in reason


def test_grouped_comparison_builds_a_bar_chart_ranked_by_change_magnitude() -> None:
    comparison = ComparisonResult(
        value_column="revenue",
        group_column="category",
        groups=[
            ComparisonGroup(
                key="Electronics",
                status="present_in_both",
                baseline_value=100.0,
                comparison_value=40.0,
                change_abs=-60.0,
            ),
            ComparisonGroup(
                key="Furniture",
                status="present_in_both",
                baseline_value=50.0,
                comparison_value=70.0,
                change_abs=20.0,
            ),
        ],
        baseline_total=150.0,
        comparison_total=110.0,
        total_change_abs=-40.0,
    )
    analysis = AnalysisResult(kind="comparison", comparison=comparison)

    chart, reason = build_chart(analysis)

    assert reason is None
    assert chart is not None
    assert chart.chart_type == "bar"
    # Largest-magnitude change first, not insertion order.
    assert chart.points == [
        ChartPoint(label="Electronics", value=-60.0),
        ChartPoint(label="Furniture", value=20.0),
    ]


def test_comparison_with_no_groups_produces_no_chart() -> None:
    comparison = ComparisonResult(
        value_column="revenue",
        group_column="category",
        groups=[],
        baseline_total=0.0,
        comparison_total=0.0,
        total_change_abs=0.0,
    )
    analysis = AnalysisResult(kind="comparison", comparison=comparison)

    chart, reason = build_chart(analysis)

    assert chart is None
    assert reason == "The comparison produced no groups to chart."


def test_comparison_with_no_comparison_result_produces_no_chart() -> None:
    analysis = AnalysisResult(kind="comparison", comparison=None)

    chart, reason = build_chart(analysis)

    assert chart is None
    assert reason == "No comparison result was available to chart."


# -- root_cause ------------------------------------------------------------------------------


def _execution_result() -> ExecutionResult:
    return ExecutionResult(columns=["x"], rows=[], row_count=0, truncated=False, elapsed_ms=1.0)


def test_root_cause_builds_a_ranked_bar_chart_from_real_findings() -> None:
    root_cause = RootCauseResult(
        metric_column="revenue",
        period_column="month",
        baseline_period="2026-06",
        target_period="2026-07",
        overall_change_abs=-82090.74,
        overall_change_pct=-0.2421,
        findings=[
            RootCauseFinding(
                dimension="category",
                key="Electronics",
                change_abs=-62766.4,
                contribution_pct=0.7646,
                supporting_query_index=1,
            ),
            RootCauseFinding(
                dimension="category",
                key="Home & Kitchen",
                change_abs=-7100.2,
                contribution_pct=0.0865,
                supporting_query_index=1,
            ),
        ],
        queries=[
            SupportingQuery(
                purpose="primary trend",
                question="monthly revenue",
                sql="SELECT 1",
                result=_execution_result(),
                attempts=1,
            )
        ],
        resolved=True,
    )
    analysis = AnalysisResult(kind="root_cause", root_cause=root_cause)

    chart, reason = build_chart(analysis)

    assert reason is None
    assert chart == ChartSpec(
        chart_type="bar",
        title="Contribution to the change in revenue",
        metric_label="contribution",
        value_format="percent",
        y_label="Share of the change",
        points=[
            ChartPoint(label="category: Electronics", value=0.7646),
            ChartPoint(label="category: Home & Kitchen", value=0.0865),
        ],
    )
    # The builder preserves RootCauseAnalyzer's own ranking; it does not re-sort.
    assert [p.value for p in chart.points] == sorted((p.value for p in chart.points), reverse=True)


def test_root_cause_with_no_findings_produces_no_chart_and_cites_the_limitation() -> None:
    root_cause = RootCauseResult(
        metric_column="revenue",
        period_column="month",
        baseline_period="2026-06",
        target_period="2026-07",
        overall_change_abs=-82090.74,
        overall_change_pct=-0.2421,
        findings=[],
        queries=[],
        resolved=False,
        limitations=["Insufficient evidence after 1 query: no dimension explained enough."],
    )
    analysis = AnalysisResult(kind="root_cause", root_cause=root_cause)

    chart, reason = build_chart(analysis)

    assert chart is None
    assert reason is not None
    assert "Insufficient evidence after 1 query" in reason


def test_root_cause_with_no_result_produces_no_chart() -> None:
    analysis = AnalysisResult(kind="root_cause", root_cause=None)

    chart, reason = build_chart(analysis)

    assert chart is None
    assert reason == "No root-cause result was available to chart."


# -- unsupported -----------------------------------------------------------------------------


def test_multi_kpi_produces_no_chart_and_says_why() -> None:
    kpis = [
        KpiResult(operation="sum", column="total_revenue", value=100.0, row_count=1),
        KpiResult(operation="ratio", column="profit/revenue", value=0.2, row_count=1),
    ]
    analysis = AnalysisResult(kind="multi_kpi", kpis=kpis)

    chart, reason = build_chart(analysis)

    assert chart is None
    assert reason == (
        "Multiple KPIs were computed together but are not combined into one chart, "
        "because they can use different units (for example currency and a ratio)."
    )


def test_unsupported_kind_produces_no_chart() -> None:
    analysis = AnalysisResult(kind="unsupported")

    chart, reason = build_chart(analysis)

    assert chart is None
    assert reason == "No chart is available for analysis kind 'unsupported'."


# -- ChartSpec's own shape invariant ------------------------------------------------------


def test_chart_spec_rejects_a_number_chart_with_points() -> None:
    with pytest.raises(ValueError, match="requires 'value' and no 'points'"):
        ChartSpec(
            chart_type="number",
            title="x",
            metric_label="x",
            value=1.0,
            points=[ChartPoint(label="a", value=1.0)],
        )


def test_chart_spec_rejects_a_bar_chart_with_no_points() -> None:
    with pytest.raises(ValueError, match="requires at least one point"):
        ChartSpec(chart_type="bar", title="x", metric_label="x")
