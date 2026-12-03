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
    return <p className="mt-3 text-sm text-muted-foreground">The query returned no rows.</p>
  }

  const shown = result.rows.slice(0, DISPLAY_ROW_LIMIT)
  const hiddenCount = result.rows.length - shown.length

  return (
    <div className="mt-3 rounded-md border">
      <Table>
        <TableHeader>
          <TableRow>
            {result.columns.map((column) => (
              <TableHead key={column}>{column}</TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {shown.map((row, index) => (
            // rows have no stable id, so the index is the key
            <TableRow key={index}>
              {result.columns.map((column) => (
                <TableCell key={column}>{formatCell(row[column])}</TableCell>
              ))}
            </TableRow>
          ))}
        </TableBody>
      </Table>
      {(hiddenCount > 0 || result.truncated) && (
        <p className="border-t px-3 py-1.5 text-xs text-muted-foreground">
          {hiddenCount > 0 && `Showing ${shown.length} of ${result.rows.length} rows. `}
          {result.truncated && 'More rows were available than the configured row limit returned.'}
        </p>
      )}
    </div>
  )
}
