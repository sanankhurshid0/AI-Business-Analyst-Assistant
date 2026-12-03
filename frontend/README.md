# frontend

React + Vite + TypeScript user interface for the AI Business Analyst Assistant.

**Status:** Implemented in Phase 5 (application shell, Schema Explorer, chat interface),
wired to the real Text-to-SQL endpoint in Phase 7. As of Phase 10, the chat calls
`POST /api/v1/analysis/execute` (not just `/sql/generate`): it shows a computed answer, a
results table, and — when the analysis supports one — a chart (Recharts), alongside the
SQL preview and explanation. `services/chatService.ts`'s SQL-proposal-only path is kept,
unchanged, for callers that specifically want a proposal without execution. Phase 11 adds
dashboards: a supported chat answer can be saved ("Add to dashboard") to a new or existing
dashboard, and the **Dashboards** page lists, creates, renames and deletes them — see
`docs/dashboards.md`.

## Stack

| Tool                          | Use                                                                                                                                                              |
| ----------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| React 19, TypeScript (strict) | UI                                                                                                                                                               |
| Vite                          | Dev server and build. The dev server proxies `/api` and `/health` to the backend.                                                                                |
| Tailwind CSS 4                | Styling, with theme tokens in `src/index.css` (light and dark)                                                                                                   |
| shadcn/ui style components    | Button, Badge, Card, Table, Textarea and Skeleton in `src/components/ui`, built on Radix and `class-variance-authority`                                          |
| React Router                  | Chat (`/`), Schema Explorer (`/schema/:table?`), Dashboards (`/dashboards`, `/dashboards/:id`)                                                                   |
| Zustand                       | Chat state (`chatStore`) and dashboard state (`dashboardStore`)                                                                                                  |
| react-markdown + remark-gfm   | Assistant messages, rendered as Markdown without raw HTML                                                                                                        |
| highlight.js (SQL only)       | Syntax highlighting in the SQL preview                                                                                                                           |
| Recharts 3                    | Charts (Phase 10) - native React/SVG components, chosen over Plotly for a much smaller bundle and testability with Testing Library (see `docs/visualization.md`) |
| Vitest + Testing Library      | Tests                                                                                                                                                            |
| ESLint + Prettier             | Quality                                                                                                                                                          |

## Run it

```bash
cd frontend
npm install
npm run dev          # http://localhost:5173 (start the backend on port 8000 first)
```

| Command                           | Purpose                                            |
| --------------------------------- | -------------------------------------------------- |
| `npm run dev`                     | Development server with hot reload                 |
| `npm test`                        | Run the tests once (`npm run test:watch` to watch) |
| `npm run lint`                    | ESLint                                             |
| `npm run format` / `format:check` | Prettier                                           |
| `npm run typecheck`               | TypeScript without emitting                        |
| `npm run build`                   | Typecheck, then build to `dist/`                   |

## Configuration

`.env.example` documents `VITE_API_BASE_URL`. Leave it empty in development (the proxy
handles the API). Set it only when the API is on a different origin, and add that origin to
the backend's `CORS_ORIGINS`. To point the proxy at another backend, set `BACKEND_URL`
when starting Vite.

## Structure

```
src/
├── components/   layout/ (shell, backend status)  chat/  schema/  analysis/ (AnalysisResultView,
│                 shared by chat and dashboards)  dashboard/ (AddToDashboardDialog)  ui/ (shadcn-style)
├── pages/        ChatPage  SchemaExplorerPage  DashboardsPage  DashboardDetailPage  NotFoundPage
├── hooks/        useApiQuery  useHealth  useSchema  useTableSample
├── services/     api.ts (fetch wrapper)  healthService  schemaService  chatService  analysisService
│                 dashboardService
├── store/        chatStore  dashboardStore (both Zustand)
├── types/        api.ts (mirrors the backend schemas, incl. AnalysisResponse/ChartSpec/Dashboard*)
├── lib/          utils  highlight  format  exampleQuestions  analysisSummary
├── charts/       Recharts-based NumberChart / LineChartView / BarChartView, dispatched by ChartView
└── test/         Vitest setup, shared fixtures
```

## Design notes

- **One API client.** Every request goes through `services/api.ts`, which turns the
  backend's error envelope into an `ApiError` (status, code, message, request ID), and turns
  a network failure into a clear "cannot reach the backend" error.
- **Requests are cancellable.** `useApiQuery` aborts the previous request when its inputs
  change, so a slow response can never overwrite a newer one.
- **Assistant text is untrusted.** Markdown is rendered without raw HTML, and SQL is
  highlighted with highlight.js, which escapes its input.
- **The chat answers directly.** `services/analysisService.ts` calls
  `POST /api/v1/analysis/execute`, which validates and actually runs the generated SQL and
  returns a computed answer, a results table, and a chart where one applies. The
  SQL-proposal-only path (`services/chatService.ts` -> `POST /api/v1/sql/generate`) is kept,
  unchanged, for a caller that specifically wants a proposal without execution — it is not
  what the chat page calls.
- **A dashboard widget never caches a result.** `DashboardDetailPage` re-runs every widget's
  saved question through `analysisService.runAnalysis()` the moment the dashboard loads, and
  each widget's loading/success/error state is tracked independently
  (`dashboardStore.widgetAnalyses`, keyed by widget id) so one widget failing never hides or
  resets another's result.
- **No streaming yet.** Every request (chat, analysis, dashboard widgets) is a single
  request/response call; there is no server-sent-events or WebSocket streaming in this
  project.
- **Types are written by hand** to mirror the backend schemas. Generating them from the
  OpenAPI document is a candidate improvement.
