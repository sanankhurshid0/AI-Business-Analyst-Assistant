import { LayoutDashboard, Pencil, Trash2 } from 'lucide-react'
import { useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { ErrorMessage } from '@/components/ErrorMessage'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { useDashboardStore } from '@/store/dashboardStore'
import type { DashboardSummary } from '@/types/api'

function formatDate(iso: string): string {
  return new Date(iso).toLocaleString()
}

/** The `/dashboards` list: create, open, rename and delete saved dashboards. */
export function DashboardsPage() {
  const dashboards = useDashboardStore((state) => state.dashboards)
  const loading = useDashboardStore((state) => state.dashboardsLoading)
  const error = useDashboardStore((state) => state.dashboardsError)
  const loadDashboards = useDashboardStore((state) => state.loadDashboards)
  const createDashboard = useDashboardStore((state) => state.createDashboard)
  const renameDashboard = useDashboardStore((state) => state.renameDashboard)
  const deleteDashboard = useDashboardStore((state) => state.deleteDashboard)

  useEffect(() => {
    void loadDashboards()
  }, [loadDashboards])

  const [newName, setNewName] = useState('')
  const [creating, setCreating] = useState(false)
  const [renamingId, setRenamingId] = useState<number | null>(null)
  const [renameValue, setRenameValue] = useState('')
  const [renameBusy, setRenameBusy] = useState(false)
  const [deletingId, setDeletingId] = useState<number | null>(null)

  const canCreate = newName.trim().length > 0 && !creating

  async function handleCreate(event: FormEvent): Promise<void> {
    event.preventDefault()
    if (!canCreate) return
    useDashboardStore.setState({ dashboardsError: undefined })
    setCreating(true)
    const created = await createDashboard(newName.trim())
    setCreating(false)
    if (created) setNewName('')
  }

  function startRename(dashboard: DashboardSummary): void {
    useDashboardStore.setState({ dashboardsError: undefined })
    setRenamingId(dashboard.id)
    setRenameValue(dashboard.name)
  }

  function cancelRename(): void {
    setRenamingId(null)
    setRenameValue('')
  }

  async function submitRename(event: FormEvent, dashboardId: number): Promise<void> {
    event.preventDefault()
    const name = renameValue.trim()
    if (!name || renameBusy) return
    setRenameBusy(true)
    await renameDashboard(dashboardId, name)
    setRenameBusy(false)
    setRenamingId(null)
  }

  async function handleDelete(dashboardId: number): Promise<void> {
    if (deletingId !== null) return
    useDashboardStore.setState({ dashboardsError: undefined })
    setDeletingId(dashboardId)
    await deleteDashboard(dashboardId)
    setDeletingId(null)
  }

  return (
    <div className="flex h-full flex-col">
      <header className="border-b px-4 py-3">
        <h1 className="font-semibold">Dashboards</h1>
        <p className="text-sm text-muted-foreground">
          Saved questions, grouped together and re-run live every time you open them.
        </p>
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto p-4">
        <div className="mx-auto flex max-w-2xl flex-col gap-4">
          <form onSubmit={(event) => void handleCreate(event)} className="flex items-end gap-2">
            <div className="flex-1">
              <label htmlFor="new-dashboard-name" className="mb-1 block text-xs font-medium">
                New dashboard
              </label>
              <Input
                id="new-dashboard-name"
                placeholder="e.g. Monthly revenue overview"
                value={newName}
                onChange={(event) => setNewName(event.target.value)}
                disabled={creating}
              />
            </div>
            <Button type="submit" disabled={!canCreate}>
              {creating ? 'Creating…' : 'Create'}
            </Button>
          </form>

          {error && <ErrorMessage error={error} onRetry={() => void loadDashboards()} />}

          {loading && (
            <div className="flex flex-col gap-3" aria-label="Loading dashboards">
              <Skeleton className="h-20 w-full" />
              <Skeleton className="h-20 w-full" />
            </div>
          )}

          {!loading && dashboards.length === 0 && !error && (
            <div className="flex flex-col items-center gap-2 py-10 text-center text-muted-foreground">
              <LayoutDashboard className="size-8" aria-hidden />
              <p className="text-sm">No dashboards yet. Create one above to get started.</p>
            </div>
          )}

          {!loading && dashboards.length > 0 && (
            <ul className="flex flex-col gap-3">
              {dashboards.map((dashboard) => (
                <li key={dashboard.id}>
                  <Card>
                    <CardHeader className="flex-row items-center justify-between gap-2">
                      {renamingId === dashboard.id ? (
                        <form
                          onSubmit={(event) => void submitRename(event, dashboard.id)}
                          className="flex flex-1 items-center gap-2"
                        >
                          <Input
                            aria-label={`Rename ${dashboard.name}`}
                            value={renameValue}
                            onChange={(event) => setRenameValue(event.target.value)}
                            disabled={renameBusy}
                            autoFocus
                          />
                          <Button
                            type="submit"
                            size="sm"
                            disabled={renameBusy || renameValue.trim().length === 0}
                          >
                            Save
                          </Button>
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            onClick={cancelRename}
                            disabled={renameBusy}
                          >
                            Cancel
                          </Button>
                        </form>
                      ) : (
                        <>
                          <Link
                            to={`/dashboards/${dashboard.id}`}
                            className="min-w-0 flex-1 truncate font-semibold hover:underline"
                          >
                            <CardTitle className="truncate">{dashboard.name}</CardTitle>
                          </Link>
                          <div className="flex shrink-0 items-center gap-1">
                            <Button
                              variant="ghost"
                              size="icon"
                              aria-label={`Rename ${dashboard.name}`}
                              onClick={() => startRename(dashboard)}
                            >
                              <Pencil aria-hidden />
                            </Button>
                            <Button
                              variant="ghost"
                              size="icon"
                              aria-label={`Delete ${dashboard.name}`}
                              disabled={deletingId === dashboard.id}
                              onClick={() => void handleDelete(dashboard.id)}
                            >
                              <Trash2 aria-hidden />
                            </Button>
                          </div>
                        </>
                      )}
                    </CardHeader>
                    <CardContent className="flex items-center justify-between text-xs text-muted-foreground">
                      <span>
                        {dashboard.widget_count} widget{dashboard.widget_count === 1 ? '' : 's'}
                      </span>
                      <span>Updated {formatDate(dashboard.updated_at)}</span>
                    </CardContent>
                  </Card>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  )
}
