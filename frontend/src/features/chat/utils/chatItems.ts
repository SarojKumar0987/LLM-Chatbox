import type { Citation } from '@/features/chat/components/SourceList'
import type { ConversationFieldsFragment, MessageFieldsFragment } from '@/graphql/generated/graphql'
import type { LiveReply } from '@/stores/chatStore'

export function conversationTitle(c: Pick<ConversationFieldsFragment, 'title'>): string {
  return c.title?.trim() || 'New conversation'
}

export type Item =
  | { key: string; kind: 'user'; message?: MessageFieldsFragment; text: string }
  | { key: string; kind: 'assistant'; message?: MessageFieldsFragment; live?: LiveReply }

export function citations(message: MessageFieldsFragment): Citation[] {
  return message.sources.map((s) => ({
    key: `${message.id}-${s.rank}`,
    index: s.rank,
    fileName: s.fileName ?? null,
    pageStart: s.pageStart ?? null,
    pageEnd: s.pageEnd ?? null,
    snippet: s.snippet ?? null,
  }))
}

/** Saved messages of the active branch, plus the reply being streamed. An edit or a
 * regeneration replaces the branch from the changed message down while it streams. */
export function buildItems(messages: MessageFieldsFragment[], live: LiveReply | undefined): Item[] {
  let saved = messages.filter((m) => m.role !== 'SYSTEM')
  let showLiveUser = Boolean(live?.userText)
  if (live?.replacesMessageId) {
    const index = saved.findIndex((m) => m.id === live.replacesMessageId)
    if (index >= 0) {
      showLiveUser = saved[index]?.role === 'USER'
      saved = saved.slice(0, index)
    }
  } else if (live?.userMessageId && saved.some((m) => m.id === live.userMessageId)) {
    showLiveUser = false
  }
  const items: Item[] = saved.map((m) =>
    m.role === 'USER'
      ? { key: m.id, kind: 'user', message: m, text: m.content }
      : { key: m.id, kind: 'assistant', message: m },
  )
  if (live && !(live.assistantMessageId && saved.some((m) => m.id === live.assistantMessageId))) {
    if (showLiveUser && live.userText) {
      items.push({ key: `live-user-${live.conversationId}`, kind: 'user', text: live.userText })
    }
    items.push({ key: `live-${live.conversationId}`, kind: 'assistant', live })
  }
  return items
}
