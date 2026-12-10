
import { create } from 'zustand'
import { summarizeAnalysis } from '@/lib/analysisSummary'
import { runAnalysis } from '@/services/analysisService'
import type { AnalysisResponse } from '@/types/api'

export type MessageRole = 'user' | 'assistant' | 'system'

export interface ChatMessage {
  id: string
  role: MessageRole
  content: string
  /** SQL behind an assistant answer, shown in the SQL preview. */
  sql?: string
  /**
   * The full Phase 9/10 analysis behind an assistant answer.
   */
  analysis?: AnalysisResponse
}

interface ChatState {
  messages: ChatMessage[]
  isSending: boolean
  send: (question: string, connectionId?: string) => Promise<void>
  reset: () => void
}

let counter = 0
const nextId = (): string => `msg-${++counter}`

export const useChatStore = create<ChatState>((set, get) => ({
  messages: [],
  isSending: false,

  send: async (question, connectionId) => {
    const text = question.trim()
    if (!text || get().isSending) return

    set((state) => ({
      messages: [...state.messages, { id: nextId(), role: 'user', content: text }],
      isSending: true,
    }))

    try {
      const response = await runAnalysis(text, undefined, connectionId)
      const primaryQuery = response.queries[0]

      set((state) => ({
        messages: [
          ...state.messages,
          {
            id: nextId(),
            role: 'assistant',
            content: summarizeAnalysis(response),
            sql: primaryQuery?.sql,
            analysis: response,
          },
        ],
      }))
    } catch (error) {
      const content = error instanceof Error ? error.message : 'Something went wrong.'

      set((state) => ({
        messages: [...state.messages, { id: nextId(), role: 'system', content }],
      }))
    } finally {
      set({ isSending: false })
    }
  },

  reset: () => set({ messages: [], isSending: false }),
}))
