import { ArrowLeft, X } from 'lucide-react'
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
 * re-run live through the dashboard store the moment the dashboard loads
 * (`loadDashboard`, Phase 11D) - nothing here persists or reuses a stale
 * analysis result, and each widget's loading/success/error state is
 * independent of every other widget's.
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
    <div className="flex h-full flex-col">
      <header className="flex items-center gap-3 border-b px-4 py-3">
        <Button variant="ghost" size="icon" asChild aria-label="Back to dashboards">
          <Link to="/dashboards">
            <ArrowLeft aria-hidden />
          </Link>
        </Button>
        <h1 className="truncate font-semibold">{currentDashboard?.name ?? 'Dashboard'}</h1>
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto p-4">
        <div className="mx-auto flex max-w-3xl flex-col gap-4">
          {!isValidId && (
            <p role="alert" className="text-sm text-muted-foreground">
              There is no dashboard with that address.
            </p>
          )}

          {isValidId && loading && (
            <Skeleton className="h-64 w-full" aria-label="Loading dashboard" />
          )}

          {isValidId && error && (
            <ErrorMessage error={error} onRetry={() => void loadDashboard(dashboardId)} />
          )}

          {isValidId && currentDashboard && currentDashboard.widgets.length === 0 && (
            <p className="text-sm text-muted-foreground">This dashboard has no widgets yet.</p>
          )}

          {isValidId &&
            currentDashboard &&
            currentDashboard.widgets.map((widget) => {
              const analysisState = widgetAnalyses[widget.id]
              return (
                <Card key={widget.id}>
                  <CardHeader className="flex-row items-start justify-between gap-2">
                    <div className="min-w-0">
                      <CardTitle className="truncate">{widget.title}</CardTitle>
                      <p className="mt-1 text-xs text-muted-foreground">{widget.question}</p>
                    </div>
                    <Button
                      variant="ghost"
                      size="icon"
                      aria-label={`Remove ${widget.title}`}
                      onClick={() => void removeWidget(dashboardId, widget.id)}
                    >
                      <X aria-hidden />
                    </Button>
                  </CardHeader>
                  <CardContent>
                    {(!analysisState || analysisState.status === 'loading') && (
                      <Skeleton className="h-32 w-full" aria-label={`Loading ${widget.title}`} />
                    )}
                    {analysisState?.status === 'error' && analysisState.error && (
                      <ErrorMessage
                        error={analysisState.error}
                        onRetry={() => void runWidgetAnalysis(widget)}
                      />
                    )}
                    {analysisState?.status === 'success' && analysisState.response && (
                      <AnalysisResultView analysis={analysisState.response} />
                    )}
                  </CardContent>
                </Card>
              )
            })}
        </div>
      </div>
    </div>
  )
}
