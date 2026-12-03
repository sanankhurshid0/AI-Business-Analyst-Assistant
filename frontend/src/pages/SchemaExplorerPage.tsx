import { NavLink, useParams } from 'react-router-dom'
import { ErrorMessage } from '@/components/ErrorMessage'
import { TableDetails } from '@/components/schema/TableDetails'
import { Skeleton } from '@/components/ui/skeleton'
import { useSchema } from '@/hooks/useSchema'
import { cn } from '@/lib/utils'

export function SchemaExplorerPage() {
  const { table: requested } = useParams()
  const { data: schema, error, loading, reload } = useSchema()

  return (
    <div className="flex h-full flex-col">
      <header className="border-b px-4 py-3">
        <h1 className="font-semibold">Schema Explorer</h1>
        <p className="text-sm text-muted-foreground">
          The database the assistant queries, discovered live from the backend.
        </p>
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto p-4">
        {loading && <Skeleton className="h-64 w-full" aria-label="Loading schema" />}
        {error && <ErrorMessage error={error} onRetry={reload} />}
        {schema && (
          <div className="flex flex-col gap-4 lg:flex-row">
            <nav
              aria-label="Tables"
              className="flex shrink-0 flex-row flex-wrap gap-1 lg:w-56 lg:flex-col"
            >
              {schema.tables.map((table) => (
                <NavLink
                  key={table.name}
                  to={`/schema/${table.name}`}
                  className={({ isActive }) =>
                    cn(
                      'flex items-center justify-between gap-2 rounded-md px-3 py-2 font-mono text-xs hover:bg-accent',
                      (isActive || (!requested && table === schema.tables[0])) &&
                        'bg-accent text-accent-foreground',
                    )
                  }
                >
                  {table.name}
                  <span className="text-muted-foreground">{table.columns.length}</span>
                </NavLink>
              ))}
            </nav>
            <div className="min-w-0 flex-1">
              {(() => {
                const selected = requested
                  ? schema.tables.find((table) => table.name === requested)
                  : schema.tables[0]
                return selected ? (
                  <TableDetails table={selected} relationships={schema.relationships} />
                ) : (
                  <p role="alert" className="text-sm text-muted-foreground">
                    There is no table called “{requested}”.
                  </p>
                )
              })()}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
