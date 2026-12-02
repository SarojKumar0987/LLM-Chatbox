import { useMutation } from '@apollo/client/react'
import { useCallback } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { toast } from 'sonner'

import { ROUTES } from '@/config/constants'
import {
  ArchiveConversationMutation,
  DeleteConversationMutation,
  PinConversationMutation,
  UnarchiveConversationMutation,
  UnpinConversationMutation,
  UpdateConversationMutation,
} from '@/graphql/mutations'
import { ConversationsQuery } from '@/graphql/queries'
import { errorMessage } from '@/utils/errors'

export function useConversationActions() {
  const navigate = useNavigate()
  const { conversationId: openId } = useParams()
  const options = { refetchQueries: [ConversationsQuery] }
  const [rename] = useMutation(UpdateConversationMutation, options)
  const [pin] = useMutation(PinConversationMutation, options)
  const [unpin] = useMutation(UnpinConversationMutation, options)
  const [archive] = useMutation(ArchiveConversationMutation, options)
  const [unarchive] = useMutation(UnarchiveConversationMutation, options)
  const [remove] = useMutation(DeleteConversationMutation, {
    ...options,
    update(cache, _result, { variables }) {
      if (variables)
        cache.evict({ id: cache.identify({ __typename: 'Conversation', id: variables.id }) })
      cache.gc()
    },
  })

  const run = useCallback(async (action: () => Promise<unknown>, success?: string) => {
    try {
      await action()
      if (success) toast.success(success)
      return true
    } catch (error) {
      toast.error(errorMessage(error))
      return false
    }
  }, [])

  const leaveIfOpen = useCallback(
    (id: string) => {
      if (openId === id) navigate(ROUTES.chat)
    },
    [navigate, openId],
  )

  return {
    rename: (id: string, title: string) =>
      run(() => rename({ variables: { id, input: { title } } })),
    togglePin: (id: string, pinned: boolean) =>
      run(() => (pinned ? unpin : pin)({ variables: { id } })),
    archive: async (id: string) => {
      if (await run(() => archive({ variables: { id } }), 'Conversation archived')) leaveIfOpen(id)
    },
    unarchive: (id: string) => run(() => unarchive({ variables: { id } }), 'Conversation restored'),
    remove: async (id: string) => {
      if (await run(() => remove({ variables: { id } }), 'Conversation deleted')) leaveIfOpen(id)
    },
  }
}
