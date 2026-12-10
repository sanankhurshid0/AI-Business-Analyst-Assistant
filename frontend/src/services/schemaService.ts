import { apiGet } from '@/services/api'
import type { DatabaseSchema, TablePreview } from '@/types/api'

/** Load the default or selected database schema. */
export function getSchema(
  signal?: AbortSignal,
  connectionId?: string,
): Promise<DatabaseSchema> {
  return apiGet<DatabaseSchema>(
    '/api/v1/schema',
    { connection_id: connectionId },
    signal,
  )
}

/** Load a sample of rows from a table in the default or selected database. */
export function getTableSample(
  table: string,
  limit = 10,
  signal?: AbortSignal,
  connectionId?: string,
): Promise<TablePreview> {
  return apiGet<TablePreview>(
    `/api/v1/schema/tables/${encodeURIComponent(table)}/sample`,
    { limit, connection_id: connectionId },
    signal,
  )
}