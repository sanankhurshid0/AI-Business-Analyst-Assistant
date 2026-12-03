import { CheckCircle2, X } from 'lucide-react'
import { useEffect, useId, useRef, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { ErrorMessage } from '@/components/ErrorMessage'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { ApiError, toApiError } from '@/services/api'
import { addWidget } from '@/services/dashboardService'
import { useDashboardStore } from '@/store/dashboardStore'

interface AddToDashboardDialogProps {
  onClose: () => void
  /** The saved question re-run every time the dashboard is opened - never a result snapshot. */
  question: string
  /** A starting point for the widget's title; the user can edit it before saving. */
  defaultTitle: string
}

type Mode = 'existing' | 'new'

/**
 * Lets the user save one chat answer's question as a widget on a dashboard
 * (Phase 11G) - picking an existing dashboard or creating one on the spot.
 *
 * This only ever calls the existing dashboard endpoints
 * (`services/dashboardService.ts`, Phase 11D) with the widget's `title` and
 * `question`: no analysis result, chart, or table is sent or stored here.
 * Reopening the dashboard later re-runs `question` through the same
 * analysis pipeline chat uses, exactly like every other saved widget.
 *
 * The caller mounts this only while the dialog should be open (see
 * `ChatMessageItem.tsx`) rather than passing an `open` flag - a fresh mount
 * is what gives every opening of the dialog a clean form for free, with no
 * reset-on-open effect needed.
 */
export function AddToDashboardDialog({
  onClose,
  question,
  defaultTitle,
}: AddToDashboardDialogProps) {
  const dashboards = useDashboardStore((state) => state.dashboards)
  const dashboardsLoading = useDashboardStore((state) => state.dashboardsLoading)
  const dashboardsError = useDashboardStore((state) => state.dashboardsError)
  const loadDashboards = useDashboardStore((state) => state.loadDashboards)
  const createDashboard = useDashboardStore((state) => state.createDashboard)

  const titleId = useId()
  const titleInputRef = useRef<HTMLInputElement>(null)

  const [mode, setMode] = useState<Mode>('existing')
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const [newDashboardName, setNewDashboardName] = useState('')
  const [title, setTitle] = useState(defaultTitle)
  const [submitting, setSubmitting] = useState(false)
  const [submitError, setSubmitError] = useState<ApiError | null>(null)
  const [success, setSuccess] = useState<{ dashboardId: number; dashboardName: string } | null>(
    null,
  )

  // A fresh dashboard list every time the dialog opens - it may have
  // changed since it was last fetched - and initial keyboard focus.
  useEffect(() => {
    void loadDashboards()
    titleInputRef.current?.focus()
  }, [loadDashboards])

  useEffect(() => {
    function handleKeyDown(event: KeyboardEvent): void {
      if (event.key === 'Escape') onClose()
    }
    document.addEventListener('keydown', handleKeyDown)
    return () => document.removeEventListener('keydown', handleKeyDown)
  }, [onClose])

  const hasDashboards = dashboards.length > 0
  const effectiveMode: Mode = hasDashboards ? mode : 'new'
  const trimmedTitle = title.trim()
  const trimmedNewName = newDashboardName.trim()
  const canSubmit =
    !submitting &&
    trimmedTitle.length > 0 &&
    (effectiveMode === 'existing' ? selectedId !== null : trimmedNewName.length > 0)

  async function handleSubmit(event: FormEvent): Promise<void> {
    event.preventDefault()
    if (!canSubmit || submitting) return
    setSubmitting(true)
    setSubmitError(null)

    try {
      let dashboardId: number
      let dashboardName: string

      if (effectiveMode === 'new') {
        const created = await createDashboard(trimmedNewName)
        if (!created) {
          setSubmitError(
            useDashboardStore.getState().dashboardsError ??
              toApiError(new Error('Could not create the dashboard.')),
          )
          setSubmitting(false)
          return
        }
        dashboardId = created.id
        dashboardName = created.name
      } else {
        const selected = dashboards.find((dashboard) => dashboard.id === selectedId)
        if (!selected) {
          setSubmitting(false)
          return
        }
        dashboardId = selected.id
        dashboardName = selected.name
      }

      await addWidget(dashboardId, { title: trimmedTitle, question })
      setSuccess({ dashboardId, dashboardName })
    } catch (error) {
      setSubmitError(toApiError(error))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className="w-full max-w-md rounded-lg border bg-card p-4 shadow-lg"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="mb-3 flex items-center justify-between">
          <h2 id={titleId} className="font-semibold">
            Add to dashboard
          </h2>
          <Button variant="ghost" size="icon" aria-label="Close" onClick={onClose}>
            <X aria-hidden />
          </Button>
        </div>

        {success ? (
          <div className="flex flex-col gap-3">
            <div className="flex items-start gap-2 text-sm text-success">
              <CheckCircle2 className="mt-0.5 size-4 shrink-0" aria-hidden />
              <span>Added to “{success.dashboardName}”.</span>
            </div>
            <div className="flex justify-end gap-2">
              <Button variant="outline" size="sm" onClick={onClose}>
                Done
              </Button>
              <Button size="sm" asChild>
                <Link to={`/dashboards/${success.dashboardId}`} onClick={onClose}>
                  View dashboard
                </Link>
              </Button>
            </div>
          </div>
        ) : (
          <form onSubmit={(event) => void handleSubmit(event)} className="flex flex-col gap-3">
            <div>
              <label htmlFor={`${titleId}-title`} className="mb-1 block text-xs font-medium">
                Widget title
              </label>
              <Input
                id={`${titleId}-title`}
                ref={titleInputRef}
                value={title}
                maxLength={120}
                onChange={(event) => setTitle(event.target.value)}
                disabled={submitting}
              />
            </div>

            {dashboardsError && !dashboardsLoading && (
              <ErrorMessage error={dashboardsError} onRetry={() => void loadDashboards()} />
            )}

            {dashboardsLoading && (
              <p className="text-sm text-muted-foreground">Loading dashboards…</p>
            )}

            {!dashboardsLoading && hasDashboards && (
              <div className="flex flex-col gap-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium">Dashboard</span>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => setMode(mode === 'existing' ? 'new' : 'existing')}
                    disabled={submitting}
                  >
                    {mode === 'existing' ? 'Create new dashboard' : 'Choose existing dashboard'}
                  </Button>
                </div>

                {mode === 'existing' ? (
                  <fieldset className="flex max-h-48 flex-col gap-1 overflow-y-auto">
                    <legend className="sr-only">Choose a dashboard</legend>
                    {dashboards.map((dashboard) => (
                      <label
                        key={dashboard.id}
                        className="flex items-center gap-2 rounded-md px-2 py-1.5 text-sm hover:bg-accent"
                      >
                        <input
                          type="radio"
                          name="dashboard"
                          value={dashboard.id}
                          checked={selectedId === dashboard.id}
                          onChange={() => setSelectedId(dashboard.id)}
                          disabled={submitting}
                        />
                        {dashboard.name}
                      </label>
                    ))}
                  </fieldset>
                ) : (
                  <Input
                    aria-label="New dashboard name"
                    placeholder="e.g. Monthly revenue overview"
                    value={newDashboardName}
                    maxLength={120}
                    onChange={(event) => setNewDashboardName(event.target.value)}
                    disabled={submitting}
                  />
                )}
              </div>
            )}

            {!dashboardsLoading && !hasDashboards && !dashboardsError && (
              <div>
                <label htmlFor={`${titleId}-new-name`} className="mb-1 block text-xs font-medium">
                  New dashboard name
                </label>
                <p className="mb-1 text-xs text-muted-foreground">
                  You don’t have any dashboards yet - create one to save this to.
                </p>
                <Input
                  id={`${titleId}-new-name`}
                  placeholder="e.g. Monthly revenue overview"
                  value={newDashboardName}
                  maxLength={120}
                  onChange={(event) => setNewDashboardName(event.target.value)}
                  disabled={submitting}
                />
              </div>
            )}

            {submitError && <ErrorMessage error={submitError} />}

            <div className="flex justify-end gap-2">
              <Button type="button" variant="outline" size="sm" onClick={onClose}>
                Cancel
              </Button>
              <Button type="submit" size="sm" disabled={!canSubmit}>
                {submitting ? 'Saving…' : 'Save to dashboard'}
              </Button>
            </div>
          </form>
        )}
      </div>
    </div>
  )
}
