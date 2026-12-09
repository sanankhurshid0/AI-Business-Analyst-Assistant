
import { Database, Table2 } from 'lucide-react'
import { NavLink, useParams } from 'react-router-dom'
import { ErrorMessage } from '@/components/ErrorMessage'
import { TableDetails } from '@/components/schema/TableDetails'
import { Skeleton } from '@/components/ui/skeleton'
import { useSchema } from '@/hooks/useSchema'
import { cn } from '@/lib/utils'

export function SchemaExplorerPage() {
  const { table: requested } = useParams()
  const { data: schema, error, loading, reload } = useSchema()

  const selectedTable = schema
    ? requested
      ? schema.tables.find((table) => table.name === requested)
      : schema.tables[0]
    : undefined

  return (
    <div className="flex h-full min-h-0 flex-col">
      <header className="border-b border-border pb-5">
        <div className="flex items-center gap-2 text-[10px] font-semibold uppercase tracking-[0.18em] text-muted-foreground">
          <span className="size-2 rounded-full bg-[#91D936]" />
          Database explorer
        </div>

        <div className="mt-3 flex items-start gap-3">
          <div className="flex size-11 shrink-0 items-center justify-center rounded-xl bg-[#B7FF59]/25 text-[#527D20]">
            <Database className="size-5" />
          </div>

          <div>
            <h1 className="text-xl font-bold tracking-tight">
              Schema Explorer
            </h1>
            <p className="mt-1 max-w-2xl text-sm text-muted-foreground">
              Explore the database structure used by your AI analyst.
              Tables, columns, and relationships are discovered live
              from the backend.
            </p>
          </div>
        </div>

        {schema && (
          <div className="mt-5 flex flex-wrap gap-2">
            <span className="rounded-full border border-border bg-white px-3 py-1.5 text-xs font-medium text-muted-foreground">
              {schema.tables.length} tables
            </span>
            <span className="rounded-full border border-border bg-white px-3 py-1.5 text-xs font-medium text-muted-foreground">
              {schema.tables.reduce(
                (total, table) => total + table.columns.length,
                0,
              )}{' '}
              columns
            </span>
            <span className="rounded-full border border-border bg-white px-3 py-1.5 text-xs font-medium text-muted-foreground">
              {schema.relationships.length} relationships
            </span>
          </div>
        )}
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto py-6">
        <div className="flex flex-col gap-5 lg:flex-row lg:items-start">
          {loading && (
            <div
              className="flex flex-col gap-2 lg:w-60"
              aria-label="Loading schema"
            >
              <Skeleton className="h-12 w-full rounded-xl" />
              <Skeleton className="h-10 w-full rounded-xl" />
              <Skeleton className="h-10 w-full rounded-xl" />
              <Skeleton className="h-10 w-full rounded-xl" />
            </div>
          )}

          {error && <ErrorMessage error={error} onRetry={reload} />}

          {schema && (
            <>
              <aside className="w-full shrink-0 lg:w-60">
                <div className="overflow-hidden rounded-2xl border border-border bg-white shadow-sm">
                  <div className="border-b border-border/70 bg-[#FAFBF8] px-4 py-3">
                    <div className="flex items-center gap-2">
                      <Table2 className="size-4 text-[#527D20]" />
                      <h2 className="text-xs font-bold">Database tables</h2>
                    </div>
                    <p className="mt-1 text-[11px] text-muted-foreground">
                      Select a table to inspect its structure.
                    </p>
                  </div>

                  <nav
                    aria-label="Tables"
                    className="flex flex-row gap-2 overflow-x-auto p-2 lg:flex-col lg:gap-1"
                  >
                    {schema.tables.map((table) => (
                      <NavLink
                        key={table.name}
                        to={`/schema/${table.name}`}
                        className={({ isActive }) =>
                          cn(
                            'flex shrink-0 items-center justify-between gap-3 rounded-xl px-3 py-2.5 text-left transition-colors hover:bg-[#F3F6ED] lg:w-full',
                            (isActive ||
                              (!requested && table === schema.tables[0])) &&
                              'bg-[#B7FF59]/25 text-[#527D20]',
                          )
                        }
                      >
                        <span className="font-mono text-xs font-medium">
                          {table.name}
                        </span>
                        <span className="rounded-md bg-black/5 px-2 py-0.5 text-[10px] font-semibold text-muted-foreground">
                          {table.columns.length}
                        </span>
                      </NavLink>
                    ))}
                  </nav>
                </div>
              </aside>

              <main className="min-w-0 flex-1">
                {selectedTable ? (
                  <TableDetails
                    table={selectedTable}
                    relationships={schema.relationships}
                  />
                ) : (
                  <div
                    role="alert"
                    className="rounded-2xl border border-border bg-white p-6 text-sm text-muted-foreground"
                  >
                    There is no table called "{requested}".
                  </div>
                )}
              </main>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
