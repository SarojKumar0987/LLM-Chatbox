import { describe, expect, it } from 'vitest'

import { buildItems } from '@/features/chat/utils'
import type { MessageFieldsFragment } from '@/graphql/generated/graphql'
import type { LiveReply } from '@/stores/chatStore'

function message(id: string, role: 'USER' | 'ASSISTANT', content = id): MessageFieldsFragment {
  return {
    __typename: 'Message',
    id,
    parentId: null,
    role,
    status: 'COMPLETED',
    content,
    modelId: null,
    inputTokens: null,
    outputTokens: null,
    finishReason: null,
    errorMessage: null,
    durationMs: null,
    createdAt: '2026-12-01T00:00:00Z',
    siblingIds: [id],
    sources: [],
  }
}

function live(patch: Partial<LiveReply>): LiveReply {
  return {
    conversationId: 'c1',
    userText: null,
    replacesMessageId: null,
    userMessageId: null,
    assistantMessageId: null,
    text: '',
    sources: [],
    status: 'streaming',
    error: null,
    usage: null,
    ...patch,
  }
}

const saved = [
  message('u1', 'USER'),
  message('a1', 'ASSISTANT'),
  message('u2', 'USER'),
  message('a2', 'ASSISTANT'),
]

describe('message list with a streaming reply', () => {
  it('appends the question and the streaming answer for a new message', () => {
    const items = buildItems(saved, live({ userText: 'next question', text: 'Partial' }))
    expect(items.map((i) => i.kind)).toEqual([
      'user',
      'assistant',
      'user',
      'assistant',
      'user',
      'assistant',
    ])
    const last = items.at(-1)
    expect(last?.kind === 'assistant' && last.live?.text).toBe('Partial')
  })

  it('replaces the branch from an edited question', () => {
    const items = buildItems(saved, live({ userText: 'edited', replacesMessageId: 'u2' }))
    expect(items.map((i) => i.key)).toEqual(['u1', 'a1', 'live-user-c1', 'live-c1'])
  })

  it('keeps the question when regenerating an answer', () => {
    const items = buildItems(saved, live({ replacesMessageId: 'a2' }))
    expect(items.map((i) => i.key)).toEqual(['u1', 'a1', 'u2', 'live-c1'])
  })

  it('does not duplicate messages already saved', () => {
    const withSaved = [...saved, message('u3', 'USER'), message('a3', 'ASSISTANT')]
    const items = buildItems(
      withSaved,
      live({ userText: 'u3', userMessageId: 'u3', assistantMessageId: 'a3' }),
    )
    expect(items.map((i) => i.key)).toEqual(['u1', 'a1', 'u2', 'a2', 'u3', 'a3'])
  })
})
