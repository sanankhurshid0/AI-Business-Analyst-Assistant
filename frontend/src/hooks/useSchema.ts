import { useApiQuery, type QueryState } from '@/hooks/useApiQuery'
import { getSchema } from '@/services/schemaService'
import type { DatabaseSchema } from '@/types/api'

/** Load the default or selected database schema. */
export function useSchema(
  connectionId?: string,
): QueryState<DatabaseSchema> {
  return useApiQuery(
    (signal) => getSchema(signal, connectionId),
    [connectionId],
  )
}