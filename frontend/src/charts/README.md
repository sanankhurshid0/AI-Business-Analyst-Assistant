# charts

Recharts-based chart components (Phase 10).

**Status:** Implemented.

`ChartView` dispatches a backend `ChartSpec` (`types/api.ts`) to the matching
component by `chart_type`:

- `NumberChart` - a styled card for a single KPI value (no charting library
  needed for one number).
- `LineChartView` - a trend's period-over-period line.
- `BarChartView` - a scalar or grouped comparison, or ranked root-cause
  findings.

Recharts was chosen over the Plotly placeholder this directory originally
named: it's native React/SVG (fits this project's hand-rolled component
style, unlike a Plotly-React wrapper), a fraction of Plotly.js's bundle size,
and - because it renders real SVG rather than canvas/WebGL - its output can
be asserted on directly with Testing Library in `*.test.tsx` (see those
files; `ResponsiveContainer` is the one piece mocked in tests, since jsdom
always reports a 0×0 container size).

Every chart is built purely from the backend's already-computed numbers
(`backend/visualization/builder.py`); nothing here invents a value, a label,
or a period.
