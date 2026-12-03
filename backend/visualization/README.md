# backend/visualization

Deterministic chart-specification building (Phase 10).

**Status:** Implemented.

`backend/schemas/chart.py` defines `ChartSpec`/`ChartPoint`, and
`backend/visualization/builder.py`'s `build_chart()` maps one `AnalysisResult`
(`backend/schemas/analysis_response.py`, built by the Phase 9A-9C analyzers)
to a `ChartSpec | None` - never by calling the LLM, never by running SQL, and
never by inventing a label or value not already present in the analysis.
`AnalysisService.run()` calls it once, after the analysis is fully built, and
exposes the result as `AnalysisResponse.chart`.

| `AnalysisResult.kind` | Chart | Source data |
|---|---|---|
| `kpi` | `number` | the single computed KPI value |
| `trend` | `line` | one point per period, in the trend's own order |
| `comparison` | `bar` | two bars (baseline/comparison), or one bar per group's `change_abs` when grouped |
| `root_cause` | `bar` | one bar per finding, already ranked by `RootCauseAnalyzer` |
| `outliers` / `unsupported` | none | no chart type is defined for these in this phase |

When a chart can't be honestly built (missing data, too few points, an
unsupported kind), `build_chart()` returns `None` plus a reason string, which
`AnalysisService` surfaces in `AnalysisResponse.limitations` - never a chart
with fabricated or placeholder values. See `tests/unit/test_chart_builder.py`
for the full set of covered and declined cases.
