import { ErrorMessage } from '@/components/ErrorMessage'
import { Skeleton } from '@/components/ui/skeleton'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { useTableSample } from '@/hooks/useTableSample'
import { formatCell } from '@/lib/format'

/** The first few rows of a table, straight from the database. */
export function SamplePreview({ table, limit = 5 }: { table: string; limit?: number }) {
  const { data, error, loading, reload } = useTableSample(table, limit)

  if (loading) return <Skeleton className="h-32 w-full" aria-label="Loading sample rows" />
  if (error) return <ErrorMessage error={error} onRetry={reload} />
  if (!data) return null

  return (
    <Table aria-label={`Sample rows from ${table}`}>
      <TableHeader>
        <TableRow>
          {data.columns.map((column) => (
            <TableHead key={column}>{column}</TableHead>
          ))}
        </TableRow>
      </TableHeader>
      <TableBody>
        {data.rows.map((row, index) => (
          <TableRow key={index}>
            {data.columns.map((column) => (
              <TableCell key={column} className="font-mono text-xs">
                {formatCell(row[column])}
              </TableCell>
            ))}
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}
