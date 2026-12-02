import { CombinedGraphQLErrors } from '@apollo/client'
import { useApolloClient } from '@apollo/client/react'
import { useCallback, useEffect, useRef } from 'react'
import type { Observable, Subscription } from 'rxjs'
import { toast } from 'sonner'

import type {
  ChatEventFieldsFragment,
  EditMessageInput,
  RegenerateInput,
  SendMessageInput,
} from '@/graphql/generated/graphql'
import {
  ConversationsQuery,
  EntitlementsQuery,
  MessagesQuery,
  RemainingLimitsQuery,
} from '@/graphql/queries'
import {
  EditMessageSubscription,
  RegenerateReplySubscription,
  SendMessageSubscription,
} from '@/graphql/subscriptions'
import { useChatStore } from '@/stores/chatStore'
import { errorMessage } from '@/utils/errors'

type StreamRequest =
  | { kind: 'send'; conversationId: string; input: SendMessageInput }
  | { kind: 'edit'; conversationId: string; messageId: string; input: EditMessageInput }
  | { kind: 'regenerate'; conversationId: string; messageId: string; input: RegenerateInput }

function clientRequestId(): string {
  return crypto.randomUUID()
}

/** The backend rejects a second subscription with an already-used clientRequestId as a
 * CONFLICT naming the saved message. That only happens when graphql-ws re-subscribes after
 * a reconnect, because every new request gets a fresh id. */
export function isReplayedRequest(error: unknown): boolean {
  if (!CombinedGraphQLErrors.is(error)) return false
  return error.errors.some((e) => {
    const details = e.extensions?.details as { message_id?: unknown } | undefined
    return e.extensions?.code === 'CONFLICT' && typeof details?.message_id === 'string'
  })
}

/** Streams replies over the GraphQL WebSocket into the chat store. Each conversation has
 * at most one stream; the saved messages are refetched when it ends. */
export function useChatStream() {
  const client = useApolloClient()
  const subscriptions = useRef(new Map<string, Subscription>())

  useEffect(() => {
    const active = subscriptions.current
    return () => {
      active.forEach((s) => s.unsubscribe())
      active.clear()
    }
  }, [])

  const finish = useCallback(
    async (conversationId: string) => {
      subscriptions.current.delete(conversationId)
      await client.refetchQueries({
        include: [MessagesQuery, ConversationsQuery, RemainingLimitsQuery, EntitlementsQuery],
      })
      const live = useChatStore.getState().live[conversationId]
      if (live && live.status !== 'error') useChatStore.getState().clearReply(conversationId)
    },
    [client],
  )

  const handleEvent = useCallback((conversationId: string, event: ChatEventFieldsFragment) => {
    const store = useChatStore.getState()
    switch (event.__typename) {
      case 'MessageStartEvent':
        store.updateReply(conversationId, {
          userMessageId: event.userMessageId,
          assistantMessageId: event.assistantMessageId,
          status: 'streaming',
        })
        break
      case 'SourcesEvent':
        store.updateReply(conversationId, {
          sources: event.sources.map((s) => ({
            index: s.index,
            documentId: s.documentId,
            fileName: s.fileName,
            pageStart: s.pageStart ?? null,
            pageEnd: s.pageEnd ?? null,
            snippet: s.snippet ?? null,
          })),
        })
        break
      case 'DeltaEvent':
        store.appendText(conversationId, event.text)
        break
      case 'DoneEvent':
        store.updateReply(conversationId, {
          status: 'done',
          usage: event.usage
            ? { inputTokens: event.usage.inputTokens, outputTokens: event.usage.outputTokens }
            : null,
        })
        break
      case 'ErrorEvent':
        store.updateReply(conversationId, { status: 'error', error: event.message })
        break
      default:
        break
    }
  }, [])

  const start = useCallback(
    (request: StreamRequest, userText: string | null) => {
      const { conversationId } = request
      subscriptions.current.get(conversationId)?.unsubscribe()
      useChatStore.getState().startReply({
        conversationId,
        userText,
        replacesMessageId: request.kind === 'send' ? null : request.messageId,
        userMessageId: null,
        assistantMessageId: null,
        text: '',
        sources: [],
        status: 'connecting',
        error: null,
        usage: null,
      })

      const observable: Observable<{ data?: unknown; error?: unknown }> =
        request.kind === 'send'
          ? client.subscribe({
              query: SendMessageSubscription,
              variables: {
                conversationId,
                input: { ...request.input, clientRequestId: clientRequestId() },
              },
            })
          : request.kind === 'edit'
            ? client.subscribe({
                query: EditMessageSubscription,
                variables: {
                  conversationId,
                  messageId: request.messageId,
                  input: { ...request.input, clientRequestId: clientRequestId() },
                },
              })
            : client.subscribe({
                query: RegenerateReplySubscription,
                variables: {
                  conversationId,
                  messageId: request.messageId,
                  input: { ...request.input, clientRequestId: clientRequestId() },
                },
              })

      const fail = (error: unknown) => {
        if (isReplayedRequest(error)) {
          toast.warning('The connection dropped while the reply was streaming.', {
            id: `interrupted-${conversationId}`,
            description: 'The partial reply was saved. Use Regenerate to get a full answer.',
          })
          useChatStore.getState().updateReply(conversationId, { status: 'done' })
          return
        }
        useChatStore
          .getState()
          .updateReply(conversationId, { status: 'error', error: errorMessage(error) })
      }

      const subscription = observable.subscribe({
        next: (result) => {
          if (result.error) {
            fail(result.error)
            return
          }
          const data = result.data as Record<string, ChatEventFieldsFragment> | undefined
          const event = data ? Object.values(data)[0] : undefined
          if (event) handleEvent(conversationId, event)
        },
        error: (error: unknown) => {
          fail(error)
          void finish(conversationId)
        },
        complete: () => void finish(conversationId),
      })
      subscriptions.current.set(conversationId, subscription)
    },
    [client, finish, handleEvent],
  )

  return { start }
}
