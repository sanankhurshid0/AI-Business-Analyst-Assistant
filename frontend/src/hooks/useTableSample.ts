import { useApiQuery, type QueryState } from '@/hooks/useApiQuery'
import { getTableSample } from '@/services/schemaService'
import type { TablePreview } from '@/types/api'

/** Load a sample of rows from a table in the default or selected database. */
export function useTableSample(
  table: string,
  limit = 5,
  connectionId?: string,
): QueryState<TablePreview> {
  return useApiQuery(
    (signal) => getTableSample(table, limit, signal, connectionId),
    [table, limit, connectionId],
  )
}