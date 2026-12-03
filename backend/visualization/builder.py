"""Deterministic chart-spec builders (Phase 10).

One pure function per ``AnalysisResult.kind`` ("kpi", "trend", "comparison",
"root_cause"), each ``AnalysisResult -> (ChartSpec | None, str | None)``: the
second element is a human-readable reason, filled in only when no chart is
returned, so the caller (``AnalysisService``) can surface it as a limitation
instead of a silent gap. No function here calls the LLM, executes SQL, or
invents a label/value that is not already present in the analyzer's own
result — see the ``backend.schemas.chart`` module docstring.

Every chart type drawn here traces directly to the data already computed by
the unmodified Phase 9A-9C analyzers:

- ``kpi``   -> ``"number"``: the single computed KPI value.
- ``trend`` -> ``"line"``: one point per period, in the trend's own order.
- ``comparison`` -> ``"bar"``: two bars (baseline/comparison) for a scalar
  comparison, or one bar per group's ``change_abs`` for a grouped one.
- ``root_cause`` -> ``"bar"``: one bar per finding, ranked by contribution
  (already sorted by ``RootCauseAnalyzer``), using real ``contribution_pct``
  values — never a fabricated or estimated share.

"multi_kpi" analyses are declined with a stated reason (the KPIs can mix units).

``outliers`` has no chart of its own in this phase (it rides alongside a
trend's "number"/"line" chart, not as a separate chart type); "unsupported"
analyses never produce a chart.
"""

from backend.analysis.comparison import ComparisonResult
from backend.analysis.root_cause import RootCauseResult
from backend.analysis.trend import TrendResult
from backend.schemas.analysis import KpiResult
from backend.schemas.analysis_response import AnalysisResult
from backend.schemas.chart import ChartPoint, ChartSpec

_MIN_TREND_POINTS = 2


def build_chart(analysis: AnalysisResult) -> tuple[ChartSpec | None, str | None]:
    """Build the one chart ``analysis`` supports, or explain why there isn't one."""
    if analysis.kind == "kpi":
        return _build_kpi_chart(analysis.kpi)
    if analysis.kind == "multi_kpi":
        # Several KPIs from one row can mix units (currency, a ratio, a count), and a
        # ChartSpec carries a single value format, so one shared chart would
        # misrepresent at least one of them. Declined explicitly, never approximated.
        return None, (
            "Multiple KPIs were computed together but are not combined into one chart, "
            "because they can use different units (for example currency and a ratio)."
        )
    if analysis.kind == "trend":
        return _build_trend_chart(analysis.trend)
    if analysis.kind == "comparison":
        return _build_comparison_chart(analysis.comparison)
    if analysis.kind == "root_cause":
        return _build_root_cause_chart(analysis.root_cause)
    return None, f"No chart is available for analysis kind {analysis.kind!r}."


def _build_kpi_chart(kpi: KpiResult | None) -> tuple[ChartSpec | None, str | None]:
    if kpi is None:
        return None, "No KPI result was available to chart."
    spec = ChartSpec(
        chart_type="number",
        title=f"{kpi.operation} of {kpi.column}",
        metric_label=kpi.column,
        value=kpi.value,
    )
    return spec, None


def _build_trend_chart(trend: TrendResult | None) -> tuple[ChartSpec | None, str | None]:
    if trend is None:
        return None, "No trend result was available to chart."
    if len(trend.points) < _MIN_TREND_POINTS:
        return None, (
            f"The trend has only {len(trend.points)} usable period(s); at least "
            f"{_MIN_TREND_POINTS} are needed for a line chart."
        )
    points = [ChartPoint(label=p.period, value=p.value) for p in trend.points]
    spec = ChartSpec(
        chart_type="line",
        title=f"{trend.value_column} by {trend.period_column}",
        metric_label=trend.value_column,
        x_label=trend.period_column,
        y_label=trend.value_column,
        points=points,
    )
    return spec, None


def _build_comparison_chart(
    comparison: ComparisonResult | None,
) -> tuple[ChartSpec | None, str | None]:
    if comparison is None:
        return None, "No comparison result was available to chart."

    if comparison.group_column is None:
        # The scalar (single-group) shape AnalysisService's "comparison" branch
        # always produces: one baseline value and one comparison value. The
        # original period labels were already consumed while ordering the
        # rows chronologically (Post-9D fix) and are not part of
        # ComparisonResult, so generic, honest axis labels are used instead
        # of inventing period text that isn't actually known here.
        if not comparison.groups:
            return None, "The comparison produced no groups to chart."
        group = comparison.groups[0]
        if group.baseline_value is None or group.comparison_value is None:
            return None, (
                "The comparison is missing a value on one side, so a bar chart "
                "would misrepresent it."
            )
        points = [
            ChartPoint(label="Baseline", value=group.baseline_value),
            ChartPoint(label="Comparison", value=group.comparison_value),
        ]
        spec = ChartSpec(
            chart_type="bar",
            title=f"{comparison.value_column}: baseline vs. comparison",
            metric_label=comparison.value_column,
            y_label=comparison.value_column,
            points=points,
        )
        return spec, None

    # Grouped comparison (group_column set): one bar per group's actual
    # change, ranked by magnitude, largest first.
    if not comparison.groups:
        return None, "The comparison produced no groups to chart."
    ranked = sorted(comparison.groups, key=lambda g: abs(g.change_abs), reverse=True)
    points = [ChartPoint(label=g.key, value=g.change_abs) for g in ranked]
    spec = ChartSpec(
        chart_type="bar",
        title=f"Change in {comparison.value_column} by {comparison.group_column}",
        metric_label=comparison.value_column,
        x_label=comparison.group_column,
        y_label=f"Change in {comparison.value_column}",
        points=points,
    )
    return spec, None


def _build_root_cause_chart(
    root_cause: RootCauseResult | None,
) -> tuple[ChartSpec | None, str | None]:
    if root_cause is None:
        return None, "No root-cause result was available to chart."
    if not root_cause.findings:
        reason = (
            "; ".join(root_cause.limitations)
            if root_cause.limitations
            else "No dimension explained a meaningful share of the change."
        )
        return None, f"No root-cause findings to chart: {reason}"
    # RootCauseAnalyzer already ranks findings by |contribution_pct| descending
    # (backend/analysis/root_cause.py); that order is preserved, not re-derived.
    points = [
        ChartPoint(label=f"{f.dimension}: {f.key}", value=f.contribution_pct)
        for f in root_cause.findings
    ]
    spec = ChartSpec(
        chart_type="bar",
        title=f"Contribution to the change in {root_cause.metric_column}",
        metric_label="contribution",
        value_format="percent",
        x_label=None,
        y_label="Share of the change",
        points=points,
    )
    return spec, None
