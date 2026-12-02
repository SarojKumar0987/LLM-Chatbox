import { useMutation, useQuery } from '@apollo/client/react'
import { useCallback, useMemo } from 'react'
import { useNavigate } from 'react-router-dom'
import { toast } from 'sonner'

import { ROUTES } from '@/config/constants'
import { useChatStream } from '@/features/chat/hooks/useChatStream'
import {
  CreateConversationMutation,
  RateMessageMutation,
  SetActiveMessageMutation,
  StopGenerationMutation,
  UpdateConversationMutation,
} from '@/graphql/mutations'
import {
  ConversationDocumentsQuery,
  ConversationQuery,
  ConversationsQuery,
  MessagesQuery,
  ModelsQuery,
} from '@/graphql/queries'
import { useChatStore } from '@/stores/chatStore'
import { errorMessage } from '@/utils/errors'

const MESSAGE_LIMIT = 200

export function useModels() {
  const { data, loading, error } = useQuery(ModelsQuery, { fetchPolicy: 'cache-first' })
  const models = data?.models ?? []
  const defaultModel =
    models.find((m) => m.isDefault && m.available) ?? models.find((m) => m.available)
  return { models, defaultModel, loading, error }
}

export function useChat(conversationId: string | null) {
  const navigate = useNavigate()
  const { start } = useChatStream()
  const selectedModelId = useChatStore((s) => s.selectedModelId)
  const setSelectedModel = useChatStore((s) => s.setSelectedModel)
  const useDocuments = useChatStore((s) => s.useDocuments)
  const live = useChatStore((s) => (conversationId ? s.live[conversationId] : undefined))
  const { models, defaultModel } = useModels()

  const conversation = useQuery(ConversationQuery, {
    variables: { id: conversationId ?? '' },
    skip: !conversationId,
  })
  const messages = useQuery(MessagesQuery, {
    variables: { conversationId: conversationId ?? '', offset: 0, limit: MESSAGE_LIMIT },
    skip: !conversationId,
    fetchPolicy: 'cache-and-network',
  })
  const documents = useQuery(ConversationDocumentsQuery, {
    variables: { conversationId: conversationId ?? '' },
    skip: !conversationId,
  })

  const [createConversation] = useMutation(CreateConversationMutation, {
    refetchQueries: [ConversationsQuery],
  })
  const [updateConversation] = useMutation(UpdateConversationMutation)
  const [setActiveMessage] = useMutation(SetActiveMessageMutation, {
    refetchQueries: [MessagesQuery],
    awaitRefetchQueries: true,
  })
  const [stopGeneration] = useMutation(StopGenerationMutation)
  const [rateMessage] = useMutation(RateMessageMutation)

  const modelId =
    conversation.data?.conversation.modelId ?? selectedModelId ?? defaultModel?.id ?? null
  const model = useMemo(() => models.find((m) => m.id === modelId) ?? null, [models, modelId])
  const attachedDocuments = documents.data?.conversationDocuments ?? []
  const streaming =
    live !== undefined && ['connecting', 'streaming', 'stopping'].includes(live.status)

  const generationOptions = useCallback(
    () => ({
      modelId,
      useDocuments: attachedDocuments.length > 0 && useDocuments ? true : null,
    }),
    [modelId, attachedDocuments.length, useDocuments],
  )

  const send = useCallback(
    async (content: string) => {
      let id = conversationId
      if (!id) {
        try {
          const result = await createConversation({ variables: { input: { modelId } } })
          id = result.data?.createConversation.id ?? null
        } catch (error) {
          toast.error(errorMessage(error, 'Could not start a conversation'))
          return
        }
        if (!id) return
        navigate(ROUTES.chatConversation(id))
      }
      start(
        { kind: 'send', conversationId: id, input: { content, ...generationOptions() } },
        content,
      )
    },
    [conversationId, createConversation, generationOptions, modelId, navigate, start],
  )

  const edit = useCallback(
    (messageId: string, content: string) => {
      if (!conversationId) return
      start(
        { kind: 'edit', conversationId, messageId, input: { content, ...generationOptions() } },
        content,
      )
    },
    [conversationId, generationOptions, start],
  )

  const regenerate = useCallback(
    (assistantMessageId: string) => {
      if (!conversationId) return
      start(
        {
          kind: 'regenerate',
          conversationId,
          messageId: assistantMessageId,
          input: generationOptions(),
        },
        null,
      )
    },
    [conversationId, generationOptions, start],
  )

  const liveAssistantId = live?.assistantMessageId ?? null
  const stop = useCallback(async () => {
    if (!conversationId || !liveAssistantId) return
    useChatStore.getState().updateReply(conversationId, { status: 'stopping' })
    try {
      await stopGeneration({
        variables: { conversationId, messageId: liveAssistantId },
      })
    } catch (error) {
      toast.error(errorMessage(error, 'Could not stop the reply'))
    }
  }, [conversationId, liveAssistantId, stopGeneration])

  const switchBranch = useCallback(
    async (messageId: string) => {
      if (!conversationId) return
      try {
        await setActiveMessage({ variables: { conversationId, messageId } })
      } catch (error) {
        toast.error(errorMessage(error))
      }
    },
    [conversationId, setActiveMessage],
  )

  const rate = useCallback(
    async (messageId: string, rating: 1 | -1) => {
      try {
        await rateMessage({ variables: { messageId, input: { rating } } })
        toast.success('Thanks for the feedback')
      } catch (error) {
        toast.error(errorMessage(error))
      }
    },
    [rateMessage],
  )

  const changeModel = useCallback(
    async (id: string) => {
      setSelectedModel(id)
      if (conversationId) {
        try {
          await updateConversation({ variables: { id: conversationId, input: { modelId: id } } })
        } catch (error) {
          toast.error(errorMessage(error))
        }
      }
    },
    [conversationId, setSelectedModel, updateConversation],
  )

  const retryLast = useCallback(() => {
    if (!conversationId || !live) return
    const { userText, replacesMessageId } = live
    useChatStore.getState().clearReply(conversationId)
    if (replacesMessageId && userText) edit(replacesMessageId, userText)
    else if (replacesMessageId) regenerate(replacesMessageId)
    else if (userText) void send(userText)
  }, [conversationId, edit, live, regenerate, send])

  return {
    conversation: conversation.data?.conversation ?? null,
    conversationError: conversation.error,
    messages: messages.data?.messages.items ?? [],
    messagesLoading: messages.loading && !messages.data,
    messagesError: messages.error,
    refetchMessages: messages.refetch,
    attachedDocuments,
    models,
    model,
    modelId,
    live,
    streaming,
    send,
    edit,
    regenerate,
    stop,
    switchBranch,
    rate,
    changeModel,
    retryLast,
    dismissError: () => conversationId && useChatStore.getState().clearReply(conversationId),
  }
}
