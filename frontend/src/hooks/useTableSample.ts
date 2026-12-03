import { useApiQuery, type QueryState } from '@/hooks/useApiQuery'
import { getTableSample } from '@/services/schemaService'
import type { TablePreview } from '@/types/api'

/** Load the first rows of a table. */
export function useTableSample(table: string, limit = 5): QueryState<TablePreview> {
  return useApiQuery((signal) => getTableSample(table, limit, signal), [table, limit])
}
