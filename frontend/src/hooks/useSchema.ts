import { useApiQuery, type QueryState } from '@/hooks/useApiQuery'
import { getSchema } from '@/services/schemaService'
import type { DatabaseSchema } from '@/types/api'

/** Load the discovered database schema. */
export function useSchema(): QueryState<DatabaseSchema> {
  return useApiQuery((signal) => getSchema(signal), [])
}
