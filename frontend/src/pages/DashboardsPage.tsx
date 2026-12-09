
import {
  ArrowUpRight,
  LayoutDashboard,
  Pencil,
  Plus,
  Trash2,
} from 'lucide-react'
import { useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { ErrorMessage } from '@/components/ErrorMessage'
import { Button } from '@/components/ui/button'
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
    <div className="flex h-full min-h-0 flex-col">
      <header className="border-b border-border pb-6">
        <div className="flex items-center gap-2 text-[10px] font-semibold uppercase tracking-[0.18em] text-muted-foreground">
          <span className="size-2 rounded-full bg-[#91D936]" />
          Business intelligence
        </div>

        <div className="mt-3 flex flex-wrap items-end justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold tracking-tight">My Dashboards</h1>
            <p className="mt-1 text-sm text-muted-foreground">
              Your saved business questions, organized in one place.
            </p>
          </div>

          <span className="rounded-full border border-border bg-card px-3 py-1.5 text-xs font-medium text-muted-foreground">
            {dashboards.length} dashboard{dashboards.length === 1 ? '' : 's'}
          </span>
        </div>
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto py-7">
        <div className="mx-auto flex w-full max-w-5xl flex-col gap-7">
          <section className="rounded-2xl border border-border bg-white p-5 shadow-sm md:p-6">
            <div className="mb-4 flex items-center gap-3">
              <div className="flex size-10 items-center justify-center rounded-xl bg-[#B7FF59]/30 text-[#527D20]">
                <Plus className="size-5" />
              </div>
              <div>
                <h2 className="text-sm font-bold">Create a dashboard</h2>
                <p className="text-xs text-muted-foreground">
                  Give your collection of business insights a name.
                </p>
              </div>
            </div>

            <form
              onSubmit={(event) => void handleCreate(event)}
              className="flex flex-col gap-3 sm:flex-row sm:items-end"
            >
              <div className="flex-1">
                <label
                  htmlFor="new-dashboard-name"
                  className="mb-1.5 block text-xs font-semibold text-foreground"
                >
                  Dashboard name
                </label>
                <Input
                  id="new-dashboard-name"
                  placeholder="e.g. Monthly revenue overview"
                  value={newName}
                  onChange={(event) => setNewName(event.target.value)}
                  disabled={creating}
                  className="h-11 rounded-xl"
                />
              </div>

              <Button
                type="submit"
                disabled={!canCreate}
                className="h-11 rounded-xl bg-[#B7FF59] px-5 font-semibold text-[#191C19] hover:bg-[#A5ED48]"
              >
                <Plus className="size-4" />
                {creating ? 'Creating…' : 'Create dashboard'}
              </Button>
            </form>
          </section>

          {error && (
            <ErrorMessage error={error} onRetry={() => void loadDashboards()} />
          )}

          {loading && (
            <div className="flex flex-col gap-3" aria-label="Loading dashboards">
              <Skeleton className="h-28 w-full rounded-2xl" />
              <Skeleton className="h-28 w-full rounded-2xl" />
            </div>
          )}

          {!loading && dashboards.length === 0 && !error && (
            <div className="flex flex-col items-center gap-3 rounded-2xl border border-dashed border-border bg-card/60 px-5 py-14 text-center">
              <div className="flex size-14 items-center justify-center rounded-2xl bg-[#B7FF59]/25 text-[#527D20]">
                <LayoutDashboard className="size-7" />
              </div>
              <h2 className="text-base font-bold text-foreground">
                Your dashboard space is empty
              </h2>
              <p className="max-w-sm text-sm leading-6 text-muted-foreground">
                Create your first dashboard to organize and revisit your saved business insights.
              </p>
            </div>
          )}

          {!loading && dashboards.length > 0 && (
            <section>
              <div className="mb-4 flex items-center justify-between">
                <div>
                  <h2 className="text-base font-bold">Your collections</h2>
                  <p className="mt-1 text-xs text-muted-foreground">
                    Open a dashboard to explore its saved insights.
                  </p>
                </div>
              </div>

              <ul className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                {dashboards.map((dashboard) => (
                  <li key={dashboard.id}>
                    <article className="group h-full rounded-2xl border border-border bg-white p-5 shadow-sm transition-all hover:-translate-y-0.5 hover:border-[#B7FF59] hover:shadow-md">
                      {renamingId === dashboard.id ? (
                        <form
                          onSubmit={(event) => void submitRename(event, dashboard.id)}
                          className="flex flex-col gap-3"
                        >
                          <Input
                            aria-label={`Rename ${dashboard.name}`}
                            value={renameValue}
                            onChange={(event) => setRenameValue(event.target.value)}
                            disabled={renameBusy}
                            autoFocus
                            className="h-10 rounded-xl"
                          />
                          <div className="flex gap-2">
                            <Button
                              type="submit"
                              size="sm"
                              disabled={renameBusy || renameValue.trim().length === 0}
                              className="rounded-lg bg-[#B7FF59] text-[#191C19] hover:bg-[#A5ED48]"
                            >
                              Save
                            </Button>
                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              onClick={cancelRename}
                              disabled={renameBusy}
                              className="rounded-lg"
                            >
                              Cancel
                            </Button>
                          </div>
                        </form>
                      ) : (
                        <>
                          <div className="flex items-start gap-3">
                            <div className="flex size-11 shrink-0 items-center justify-center rounded-xl bg-[#B7FF59]/25 text-[#527D20]">
                              <LayoutDashboard className="size-5" />
                            </div>

                            <div className="min-w-0 flex-1">
                              <Link
                                to={`/dashboards/${dashboard.id}`}
                                className="group/link inline-flex max-w-full items-center gap-1"
                              >
                                <h3 className="truncate text-sm font-bold text-foreground group-hover/link:text-[#527D20]">
                                  {dashboard.name}
                                </h3>
                                <ArrowUpRight className="size-4 shrink-0 text-muted-foreground opacity-0 transition-opacity group-hover/link:opacity-100" />
                              </Link>
                              <p className="mt-1 text-xs text-muted-foreground">
                                {dashboard.widget_count} saved insight{dashboard.widget_count === 1 ? '' : 's'}
                              </p>
                            </div>

                            <div className="flex shrink-0 items-center gap-1">
                              <Button
                                variant="ghost"
                                size="icon"
                                aria-label={`Rename ${dashboard.name}`}
                                onClick={() => startRename(dashboard)}
                                className="size-8 rounded-lg text-muted-foreground hover:bg-[#B7FF59]/20 hover:text-[#527D20]"
                              >
                                <Pencil className="size-4" aria-hidden="true" />
                              </Button>
                              <Button
                                variant="ghost"
                                size="icon"
                                aria-label={`Delete ${dashboard.name}`}
                                disabled={deletingId === dashboard.id}
                                onClick={() => void handleDelete(dashboard.id)}
                                className="size-8 rounded-lg text-muted-foreground hover:bg-red-50 hover:text-red-600"
                              >
                                <Trash2 className="size-4" aria-hidden="true" />
                              </Button>
                            </div>
                          </div>

                          <div className="mt-5 flex items-center justify-between border-t border-border/70 pt-3">
                            <span className="text-[11px] text-muted-foreground">
                              Updated {formatDate(dashboard.updated_at)}
                            </span>
                            <Link
                              to={`/dashboards/${dashboard.id}`}
                              className="text-xs font-semibold text-[#527D20] hover:underline"
                            >
                              Open dashboard
                            </Link>
                          </div>
                        </>
                      )}
                    </article>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>
      </div>
    </div>
  )
}
