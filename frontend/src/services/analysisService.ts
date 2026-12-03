import { apiPost } from '@/services/api'
import type { AnalysisResponse } from '@/types/api'

/**
 * Ask the assistant a business question and get back a real, computed answer.
 *
 * Calls ``POST /api/v1/analysis/execute`` (Phase 9D), which runs the full
 * Checkpoint 8A-8F validate-and-execute pipeline and then one of the
 * Phase 9A-9C deterministic analyzers, plus (Phase 10) a chart built purely
 * from that analysis's own numbers. Unlike ``chatService.askAssistant``
 * (Phase 7's SQL-proposal-only endpoint, kept for compatibility), the SQL
 * here has actually been run — every number in the response traces back to
 * one of its ``queries``.
 */
export function runAnalysis(question: string, signal?: AbortSignal): Promise<AnalysisResponse> {
  return apiPost<AnalysisResponse>('/api/v1/analysis/execute', { question }, signal)
}
