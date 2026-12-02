import { create } from 'zustand'
import { persist } from 'zustand/middleware'

import { STORAGE_KEYS } from '@/config/constants'

export interface StreamSource {
  index: number
  documentId: string
  fileName: string
  pageStart: number | null
  pageEnd: number | null
  snippet: string | null
}

/** A reply being streamed over the GraphQL subscription. Server state (saved messages)
 * lives in Apollo's cache; only the in-flight text lives here. */
export interface LiveReply {
  conversationId: string
  userText: string | null
  replacesMessageId: string | null
  userMessageId: string | null
  assistantMessageId: string | null
  text: string
  sources: StreamSource[]
  status: 'connecting' | 'streaming' | 'stopping' | 'done' | 'error'
  error: string | null
  usage: { inputTokens: number; outputTokens: number } | null
}

interface ChatState {
  selectedModelId: string | null
  useDocuments: boolean
  live: Record<string, LiveReply>
  setSelectedModel: (modelId: string | null) => void
  setUseDocuments: (value: boolean) => void
  startReply: (reply: LiveReply) => void
  updateReply: (conversationId: string, patch: Partial<LiveReply>) => void
  appendText: (conversationId: string, text: string) => void
  clearReply: (conversationId: string) => void
  /** Sign-out / account switch: drop in-flight replies and the previous user's model choice
   * (model ids may not exist in the next user's plan). */
  clearAll: () => void
}

export const useChatStore = create<ChatState>()(
  persist(
    (set) => ({
      selectedModelId: null,
      useDocuments: false,
      live: {},
      setSelectedModel: (selectedModelId) => set({ selectedModelId }),
      setUseDocuments: (useDocuments) => set({ useDocuments }),
      startReply: (reply) => set((s) => ({ live: { ...s.live, [reply.conversationId]: reply } })),
      updateReply: (conversationId, patch) =>
        set((s) => {
          const current = s.live[conversationId]
          return current ? { live: { ...s.live, [conversationId]: { ...current, ...patch } } } : s
        }),
      appendText: (conversationId, text) =>
        set((s) => {
          const current = s.live[conversationId]
          if (!current) return s
          return {
            live: {
              ...s.live,
              [conversationId]: { ...current, text: current.text + text, status: 'streaming' },
            },
          }
        }),
      clearReply: (conversationId) =>
        set((s) => {
          const { [conversationId]: _removed, ...rest } = s.live
          return { live: rest }
        }),
      clearAll: () => set({ live: {}, selectedModelId: null }),
    }),
    {
      name: STORAGE_KEYS.chat,
      partialize: (s) => ({ selectedModelId: s.selectedModelId, useDocuments: s.useDocuments }),
    },
  ),
)
