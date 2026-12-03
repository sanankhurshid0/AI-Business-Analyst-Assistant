import { apiPost } from '@/services/api'
import type { TextToSqlResponse } from '@/types/api'

export interface AssistantReply {
  content: string
  /** The proposed SQL, shown in the SQL preview. Not yet executed — see Phase 8. */
  sql?: string
}

/** Kept for compatibility with older callers; a plain Error works just as well. */
export class ChatUnavailableError extends Error {
  constructor(message: string) {
    super(message)
    this.name = 'ChatUnavailableError'
  }
}

/**
 * Ask the assistant a business question, getting back only a *proposed* SQL query.
 *
 * Calls the Phase 7 Text-to-SQL endpoint, which proposes a query but does not run it.
 * The chat UI itself now uses ``analysisService.runAnalysis`` instead (Phase 10), which
 * executes the SQL and computes a real answer — this function is kept, unchanged, for
 * any caller that specifically wants a proposal without execution (its own SQL preview
 * and explanation behavior is unaffected and still covered by its own tests).
 */
export async function askAssistant(question: string): Promise<AssistantReply> {
  const result = await apiPost<TextToSqlResponse>('/api/v1/sql/generate', { question })

  const lines = [
    result.explanation,
    '',
    '_This SQL has not been run yet — execution arrives in a later phase._',
  ]
  if (result.assumptions.length > 0) {
    lines.push('', '**Assumptions:**', ...result.assumptions.map((a) => `- ${a}`))
  }

  return { content: lines.join('\n'), sql: result.sql }
}
