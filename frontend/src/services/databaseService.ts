import { apiGet, apiUpload } from '@/services/api'
import type { DatabaseConnectionInfo } from '@/types/api'

/** List all registered analytics database connections. */
export function getDatabases(
  signal?: AbortSignal,
): Promise<DatabaseConnectionInfo[]> {
  return apiGet<DatabaseConnectionInfo[]>(
    '/api/v1/databases',
    undefined,
    signal,
  )
}

/** Upload and register a SQLite database. */
export function uploadDatabase(
  file: File,
  name: string,
  signal?: AbortSignal,
): Promise<DatabaseConnectionInfo> {
  const formData = new FormData()
  formData.append('file', file)
  formData.append('name', name)

  return apiUpload<DatabaseConnectionInfo>(
    '/api/v1/databases/upload',
    formData,
    signal,
  )
}