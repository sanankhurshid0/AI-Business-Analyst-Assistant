import { apiGet } from '@/services/api'
import type { DatabaseSchema, TablePreview } from '@/types/api'

export function getSchema(signal?: AbortSignal): Promise<DatabaseSchema> {
  return apiGet<DatabaseSchema>('/api/v1/schema', undefined, signal)
}

export function getTableSample(
  table: string,
  limit = 10,
  signal?: AbortSignal,
): Promise<TablePreview> {
  return apiGet<TablePreview>(
    `/api/v1/schema/tables/${encodeURIComponent(table)}/sample`,
    { limit },
    signal,
  )
}
