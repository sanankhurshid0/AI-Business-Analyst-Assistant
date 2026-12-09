
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { formatCell } from '@/lib/format'
import type { ExecutionResult } from '@/types/api'

const DISPLAY_ROW_LIMIT = 50

/** The rows an executed query actually returned - never invented, never re-sorted. */
export function ResultsTable({ result }: { result: ExecutionResult }) {
  if (result.rows.length === 0) {
    return (
      <p className="mt-3 rounded-xl border border-dashed border-border p-5 text-sm text-muted-foreground">
        The query returned no rows.
      </p>
    )
  }

  const shown = result.rows.slice(0, DISPLAY_ROW_LIMIT)
  const hiddenCount = result.rows.length - shown.length

  return (
    <div className="mt-4 overflow-hidden rounded-xl border border-border/80 bg-white shadow-sm">
      <div className="overflow-x-auto">
        <Table>
          <TableHeader>
            <TableRow className="border-b border-border bg-[#F3F6EE] hover:bg-[#F3F6EE]">
              {result.columns.map((column) => (
                <TableHead
                  key={column}
                  className="h-11 whitespace-nowrap px-4 text-xs font-bold tracking-wide text-[#39452E]"
                >
                  {column}
                </TableHead>
              ))}
            </TableRow>
          </TableHeader>

          <TableBody>
            {shown.map((row, index) => (
              <TableRow
                key={index}
                className="border-b border-border/60 transition-colors hover:bg-[#F5F9EF] data-[state=selected]:bg-[#F5F9EF]"
              >
                {result.columns.map((column) => (
                  <TableCell
                    key={column}
                    className="whitespace-nowrap px-4 py-3 text-sm text-foreground"
                  >
                    {formatCell(row[column])}
                  </TableCell>
                ))}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>

      {(hiddenCount > 0 || result.truncated) && (
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border bg-[#F8FAF5] px-4 py-3">
          <p className="text-xs font-medium text-muted-foreground">
            {hiddenCount > 0
              ? `Showing ${shown.length} of ${result.rows.length} rows`
              : 'Displaying returned rows'}
          </p>

          {result.truncated && (
            <p className="text-xs text-muted-foreground">
              More rows were available than the configured row limit returned.
            </p>
          )}
        </div>
      )}
    </div>
  )
}
