
import { apiPost } from '@/services/api'
import type { AnalysisResponse } from '@/types/api'

/**
 * Ask the assistant a business question and get back a real, computed answer.
 *
 * An optional connectionId selects an uploaded database. When omitted,
 * the backend uses the default database.
 */
export function runAnalysis(
  question: string,
  signal?: AbortSignal,
  connectionId?: string,
): Promise<AnalysisResponse> {
  return apiPost<AnalysisResponse>(
    '/api/v1/analysis/execute',
    {
      question,
      ...(connectionId ? { connection_id: connectionId } : {}),
    },
    signal,
  )
}
