# Chart generation and frontend results integration (Phase 10)

Turns a finished `AnalysisResult` (Phase 9A-9C: KPI, trend, comparison, root-cause) into
an optional `ChartSpec` on the `/api/v1/analysis/execute` response, and renders the full
response — computed answer, results table, chart, SQL preview and explanation — in the
chat UI. **No chart is ever built from a fresh query or an LLM call.** Every chart is a
reshaping of numbers the analyzer already computed and validated; when a chart can't be
built honestly, the response says so instead of showing one.

```
AnalysisResult (Phase 9A-9C; already built, already validated)
   │
   ▼
build_chart()        ──► ChartSpec | None, reason | None   (pure Python; backend/visualization/builder.py)
   │
   ▼
AnalysisResponse.chart                                     (backend/schemas/analysis_response.py)
   │
   ▼
POST /api/v1/analysis/execute response
   │
   ▼
ChatPage / chatStore ──► analysisSummary (markdown answer) + ResultsTable + ChartView
```

`build_chart()` runs once, inside `AnalysisService.run()`, after `analysis` is fully
built — it never triggers a new SQL query and never calls the LLM gateway from Phase 6.
If it can't produce a chart, its reason string is appended to the response's existing
`limitations` list (the same field Phase 9's analyzers already use), so the person always
sees why, rather than a blank space or a silently missing chart.

## ChartSpec

The chart shape (`backend/schemas/chart.py`):

```json
{
  "chart_type": "line",
  "title": "revenue by month",
  "metric_label": "revenue",
  "value_format": "number",
  "x_label": "month",
  "y_label": "revenue",
  "value": null,
  "points": [
    { "label": "2026-01", "value": 48210.5 },
    { "label": "2026-02", "value": 51330.0 }
  ]
}
```

Two shapes cover everything this phase produces, enforced by a `ChartSpec` model
validator so a malformed chart fails fast rather than reaching the frontend:

- `chart_type="number"` — a single headline value, carried in `value`; `points` is empty.
  Used for a KPI.
- `chart_type` in `("line", "bar")` — an ordered list of `(label, value)` points, carried
  in `points`; `value` is unset. Used for a trend (line) or a comparison/root-cause
  (bar).

`value_format` (`"number" | "currency" | "percent"`) tells the frontend how to format
values — it never changes what value is shown, only how it's displayed.

## Dispatch: analysis kind → chart

`build_chart()` (`backend/visualization/builder.py`) is one pure function per
`AnalysisResult.kind`, each returning `(ChartSpec | None, reason | None)`:

| `AnalysisResult.kind` | Chart | Source data | Chart declined when |
|---|---|---|---|
| `kpi` | `number` | the single computed KPI value | the KPI result is missing |
| `trend` | `line` | one point per period, in the trend's own order | fewer than 2 usable periods |
| `comparison` | `bar` | two bars (baseline/comparison) for a scalar comparison, or one bar per group's `change_abs` (ranked by magnitude) for a grouped one | no groups, or a value missing on one side |
| `root_cause` | `bar` | one bar per finding, using real `contribution_pct` values, in the order `RootCauseAnalyzer` already ranked them | no findings (e.g. nothing explained a meaningful share of the change) |
| `outliers` | none | outliers ride alongside a trend's own chart; this phase defines no chart type of its own for them | always — not a gap, by design |
| `unsupported` | none | no deterministic analyzer exists yet for the question | always |

Nothing here re-sorts, re-aggregates, or estimates a value the analyzer didn't already
produce; see `backend/visualization/builder.py`'s module docstring and
`tests/unit/test_chart_builder.py` for the full set of covered and declined cases
(16 tests: one happy-path and, where applicable, one or more declined-case tests per
chart type, plus the `ChartSpec` shape-invariant validator itself).

## API

`POST /api/v1/analysis/execute` (Phase 9's endpoint; unchanged request shape) now also
returns `chart`:

```json
// response (200), abbreviated — see docs/api.md for the full AnalysisResponse shape
{
  "question": "Revenue by month in 2026",
  "analysis": { "kind": "trend", "trend": { "...": "..." } },
  "chart": {
    "chart_type": "line",
    "title": "revenue by month",
    "metric_label": "revenue",
    "points": [{ "label": "2026-01", "value": 48210.5 }]
  },
  "queries": [{ "purpose": "primary", "sql": "SELECT ...", "result": { "...": "..." } }],
  "limitations": []
}
```

When no chart is available, `"chart": null` and a plain-English reason is appended to
`limitations` — for example `"The trend has only 1 usable period(s); at least 2 are
needed for a line chart."` The one exception is `kind="unsupported"`: its own
"no deterministic analyzer" limitation is left as the single explanation, rather than
appending a second, redundant "no chart" reason. See `tests/api/test_chart_api.py`
(6 tests covering kpi, trend, comparison, root_cause resolved and unresolved, and
unsupported) for the exact request/response pairs, exercised through the real FastAPI
app and the real analysis pipeline, with only the LLM scripted.

## Frontend

`frontend/src/charts/ChartView.tsx` dispatches a `ChartSpec` to the matching component by
`chart_type`:

- `NumberChart` — a styled card for a single KPI value.
- `LineChartView` — a trend's period-over-period line.
- `BarChartView` — a scalar/grouped comparison, or ranked root-cause findings.

All three are built on [Recharts](https://recharts.org) 3, chosen over the Plotly
placeholder this directory originally named: Recharts is native React/SVG (fits this
project's existing hand-rolled component style, unlike a Plotly-React canvas/WebGL
wrapper), a small fraction of Plotly.js's bundle size, and — because it renders real SVG
— its output can be asserted on directly with Testing Library rather than only through
snapshots or prop inspection.

The chat flow (`frontend/src/store/chatStore.ts`) calls
`analysisService.runAnalysis()` → `POST /api/v1/analysis/execute` directly (not just
`/sql/generate`), and renders, per assistant message:

- a markdown answer (`lib/analysisSummary.ts`'s `summarizeAnalysis()`, built only from
  `response.analysis` and `response.limitations` — it never invents wording the backend
  didn't already justify),
- a results table (`components/chat/ResultsTable.tsx`, capped at 50 displayed rows),
- a chart, when `response.chart` is non-null (`ChartView`),
- the existing SQL preview and explanation (`components/chat/SqlPreview.tsx`, reused
  unchanged from Phase 7/8) for the primary query.

`services/chatService.ts`'s original proposal-only path (`POST /api/v1/sql/generate`,
no execution) is kept, unchanged, for any caller that specifically wants a SQL proposal
without running it — it is simply no longer what the chat page calls by default.

### Testing Recharts in jsdom

Recharts' `ResponsiveContainer` measures its container via `ResizeObserver` /
`getBoundingClientRect`, which jsdom always reports as 0×0, so it renders no children at
all under Vitest. `LineChartView.test.tsx`, `BarChartView.test.tsx`, and
`ChartView.test.tsx` mock only `ResponsiveContainer` from `recharts` — replacing it with
a function that clones its child with an explicit fixed width/height, exactly what
`ResponsiveContainer` does at runtime in a real browser — and leave every other Recharts
primitive (`Line`, `Bar`, `XAxis`, `YAxis`, `Tooltip`, `CartesianGrid`, `LineChart`,
`BarChart`) real, so assertions check genuine rendered SVG (`.recharts-line-curve` paths,
`.recharts-bar-rectangle` bars, axis tick text), not mocked props. `NumberChart.test.tsx`
needs no mock, since it renders no chart library at all.

## What's implemented vs. unverified

**Implemented and covered by automated tests:**
- Deterministic chart building for all four analyzable kinds (kpi, trend, comparison —
  both scalar and grouped, root_cause), plus the declined-chart path for each and for
  outliers/unsupported.
- The `/api/v1/analysis/execute` response's `chart` field and `limitations` behavior,
  through the real pipeline with the LLM scripted.
- Frontend rendering of all four chart components (`NumberChart`, `LineChartView`,
  `BarChartView`, `ChartView`'s dispatch), the results table, and the end-to-end chat
  flow (question → loading state → answer, table, chart, SQL preview; error and
  unsupported/empty-data cases) via Vitest + Testing Library's jsdom DOM, with real
  Recharts SVG output asserted on directly.

**Not covered / out of scope for this phase:**
- No real browser ran any of these tests — "frontend tests pass" means Vitest + jsdom +
  Testing Library, not a browser-based end-to-end test. No Playwright/Cypress
  configuration, dependency, or test directory exists anywhere in this project (true as
  of Phase 11H/11I, not only at the time this phase was built).
- No chart type beyond number/line/bar (e.g. no waterfall, pie, or map) — the governing
  spec for this phase limits root-cause to a ranked bar chart even though a waterfall
  would also be defensible, to avoid a chart shape without a clearly correct encoding of
  the underlying contribution data.
- No chart export, or chart interactivity beyond Recharts' built-in hover tooltips.

**Since this phase:** saved dashboards shipped in Phase 11 (`docs/dashboards.md`) —
every widget re-runs its saved question through this same, unmodified
`POST /api/v1/analysis/execute` pipeline, so a dashboard's charts are the identical
`ChartView` components described above, not a separate implementation. PostgreSQL
support was verified end-to-end against a live instance in Phase 11H, including a
`Decimal`-handling fix in the analysis layer (see the root `README.md`'s
"Important implementation details") — this phase's own chart-building code was not
touched by that fix, since it works purely from already-computed analyzer output.
