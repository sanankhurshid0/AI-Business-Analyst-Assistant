
import { ArrowLeft, LayoutDashboard, Sparkles, X } from 'lucide-react'
import { useEffect } from 'react'
import { Link, useParams } from 'react-router-dom'
import { AnalysisResultView } from '@/components/analysis/AnalysisResultView'
import { ErrorMessage } from '@/components/ErrorMessage'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { useDashboardStore } from '@/store/dashboardStore'

/**
 * The `/dashboards/:id` detail view. Every widget's saved question is
 * re-run live through the dashboard store the moment the dashboard loads.
 * Each widget's loading/success/error state remains independent.
 */
export function DashboardDetailPage() {
  const { id } = useParams()
  const dashboardId = id === undefined ? NaN : Number(id)
  const isValidId = id !== undefined && Number.isInteger(dashboardId)

  const currentDashboard = useDashboardStore((state) => state.currentDashboard)
  const loading = useDashboardStore((state) => state.currentDashboardLoading)
  const error = useDashboardStore((state) => state.currentDashboardError)
  const widgetAnalyses = useDashboardStore((state) => state.widgetAnalyses)
  const loadDashboard = useDashboardStore((state) => state.loadDashboard)
  const removeWidget = useDashboardStore((state) => state.removeWidget)
  const runWidgetAnalysis = useDashboardStore((state) => state.runWidgetAnalysis)

  useEffect(() => {
    if (isValidId) void loadDashboard(dashboardId)
  }, [dashboardId, isValidId, loadDashboard])

  return (
    <div className="flex h-full min-h-0 flex-col">
      <header className="flex flex-wrap items-center gap-3 border-b border-border pb-5">
        <Button
          variant="ghost"
          size="icon"
          asChild
          aria-label="Back to dashboards"
          className="rounded-xl"
        >
          <Link to="/dashboards">
            <ArrowLeft aria-hidden />
          </Link>
        </Button>

        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2 text-[10px] font-semibold uppercase tracking-[0.18em] text-muted-foreground">
            <span className="size-2 rounded-full bg-[#91D936]" />
            Business intelligence
          </div>
          <h1 className="mt-1 truncate text-xl font-bold tracking-tight">
            {currentDashboard?.name ?? 'Dashboard'}
          </h1>
          <p className="mt-1 text-xs text-muted-foreground">
            Your saved business questions and live insights.
          </p>
        </div>

        {currentDashboard && (
          <span className="rounded-full border border-border bg-white px-3 py-1.5 text-xs font-medium text-muted-foreground">
            {currentDashboard.widgets.length} saved insight
            {currentDashboard.widgets.length === 1 ? '' : 's'}
          </span>
        )}
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto py-6">
        <div className="mx-auto flex w-full max-w-5xl flex-col gap-5">
          {!isValidId && (
            <div
              role="alert"
              className="rounded-2xl border border-border bg-white p-6 text-sm text-muted-foreground"
            >
              There is no dashboard with that address.
            </div>
          )}

          {isValidId && loading && (
            <div
              className="flex flex-col gap-4"
              aria-label="Loading dashboard"
            >
              <Skeleton className="h-36 w-full rounded-2xl" />
              <Skeleton className="h-64 w-full rounded-2xl" />
            </div>
          )}

          {isValidId && error && (
            <ErrorMessage
              error={error}
              onRetry={() => void loadDashboard(dashboardId)}
            />
          )}

          {isValidId &&
            currentDashboard &&
            currentDashboard.widgets.length === 0 && (
              <div className="flex flex-col items-center gap-3 rounded-2xl border border-dashed border-border bg-white px-5 py-14 text-center">
                <div className="flex size-14 items-center justify-center rounded-2xl bg-[#B7FF59]/25 text-[#527D20]">
                  <LayoutDashboard className="size-7" />
                </div>
                <h2 className="text-base font-bold">
                  No insights saved yet
                </h2>
                <p className="max-w-sm text-sm leading-6 text-muted-foreground">
                  Head to your AI Analyst Workspace, ask a business question,
                  and save the result here.
                </p>
                <Button
                  asChild
                  className="mt-2 rounded-xl bg-[#B7FF59] font-semibold text-[#191C19] hover:bg-[#A5ED48]"
                >
                  <Link to="/">
                    <Sparkles className="size-4" />
                    Go to AI Workspace
                  </Link>
                </Button>
              </div>
            )}

          {isValidId &&
            currentDashboard &&
            currentDashboard.widgets.length > 0 && (
              <div className="grid grid-cols-1 gap-5">
                {currentDashboard.widgets.map((widget) => {
                  const analysisState = widgetAnalyses[widget.id]

                  return (
                    <Card
                      key={widget.id}
                      className="overflow-hidden rounded-2xl border-border bg-white shadow-sm"
                    >
                      <CardHeader className="flex-row items-start justify-between gap-3 space-y-0 border-b border-border/70 bg-[#FAFBF8] px-5 py-4">
                        <div className="flex min-w-0 items-start gap-3">
                          <div className="mt-0.5 flex size-9 shrink-0 items-center justify-center rounded-xl bg-[#B7FF59]/25 text-[#527D20]">
                            <Sparkles className="size-4" />
                          </div>
                          <div className="min-w-0 flex-1">
                            <CardTitle className="truncate text-sm font-bold">
                              {widget.title}
                            </CardTitle>
                            <p className="mt-1 text-xs leading-5 text-muted-foreground">
                              {widget.question}
                            </p>
                          </div>
                        </div>

                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label={`Remove ${widget.title}`}
                          onClick={() =>
                            void removeWidget(dashboardId, widget.id)
                          }
                          className="size-8 shrink-0 rounded-lg text-muted-foreground hover:bg-red-50 hover:text-red-600"
                        >
                          <X aria-hidden className="size-4" />
                        </Button>
                      </CardHeader>

                      <CardContent className="p-5">
                        {(!analysisState ||
                          analysisState.status === 'loading') && (
                          <Skeleton
                            className="h-40 w-full rounded-xl"
                            aria-label={`Loading ${widget.title}`}
                          />
                        )}

                        {analysisState?.status === 'error' &&
                          analysisState.error && (
                            <ErrorMessage
                              error={analysisState.error}
                              onRetry={() =>
                                void runWidgetAnalysis(widget)
                              }
                            />
                          )}

                        {analysisState?.status === 'success' &&
                          analysisState.response && (
                            <AnalysisResultView
                              analysis={analysisState.response}
                            />
                          )}
                      </CardContent>
                    </Card>
                  )
                })}
              </div>
            )}
        </div>
      </div>
    </div>
  )
}
