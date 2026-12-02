import { useQuery } from '@apollo/client/react'
import { FileText, Sparkles } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'

import { ErrorState } from '@/components/common/EmptyState'
import { PageLoader } from '@/components/common/Loader'
import { Switch } from '@/components/ui/Switch'
import { Label } from '@/components/ui/Label'
import { ROUTES } from '@/config/constants'
import { ChatHeader } from '@/features/chat/components/ChatHeader'
import { ChatInput } from '@/features/chat/components/ChatInput'
import { MessageList } from '@/features/chat/components/MessageList'
import { useChat } from '@/features/chat/hooks/useChat'
import { UsageIndicator } from '@/features/usage/components/UsageIndicator'
import { EntitlementsQuery } from '@/graphql/queries'
import { useAuthStore } from '@/stores/authStore'
import { useChatStore } from '@/stores/chatStore'

const SUGGESTIONS = [
  'Explain a concept like I am new to it',
  'Draft a polite follow-up email',
  'Summarise the key points of my document',
  'Write a SQL query that groups sales by month',
]

function Welcome({ onPick }: { onPick: (text: string) => void }) {
  const name = useAuthStore((s) => s.user?.fullName?.split(' ')[0])
  return (
    <div className="mx-auto flex w-full max-w-3xl flex-1 flex-col items-center justify-center gap-6 px-4 text-center">
      <Sparkles className="size-8 text-muted-foreground" />
      <h2 className="text-2xl font-semibold">
        {name ? `How can I help, ${name}?` : 'How can I help?'}
      </h2>
      <div className="grid w-full gap-2 sm:grid-cols-2">
        {SUGGESTIONS.map((text) => (
          <button
            key={text}
            type="button"
            onClick={() => onPick(text)}
            className="rounded-xl border p-3 text-left text-sm text-muted-foreground hover:bg-accent hover:text-foreground"
          >
            {text}
          </button>
        ))}
      </div>
    </div>
  )
}

export default function ChatPage() {
  const { conversationId = null } = useParams()
  const chat = useChat(conversationId)
  const useDocuments = useChatStore((s) => s.useDocuments)
  const setUseDocuments = useChatStore((s) => s.setUseDocuments)
  const entitlements = useQuery(EntitlementsQuery, { fetchPolicy: 'cache-first' })
  const remaining = entitlements.data?.entitlements.remaining
  const outOfMessages = remaining?.messagesLeftToday === 0
  const noModel = !chat.model
  const modelUnavailable = chat.model ? !chat.model.available : false

  const disabledReason = outOfMessages
    ? 'You have used today’s messages. Upgrade or wait for the reset.'
    : noModel
      ? 'No model available'
      : modelUnavailable
        ? 'This model isn’t on your plan; choose another'
        : undefined

  if (conversationId && chat.conversationError && !chat.conversation) {
    return (
      <div className="p-6">
        <ErrorState error={chat.conversationError} />
      </div>
    )
  }

  const hasDocs = chat.attachedDocuments.length > 0
  return (
    <div className="flex h-full min-h-0 flex-col">
      <ChatHeader
        conversationId={conversationId}
        title={chat.conversation?.title ?? null}
        models={chat.models}
        modelId={chat.modelId}
        onModelChange={(id) => void chat.changeModel(id)}
        modelLocked={chat.streaming}
        attachedDocuments={chat.attachedDocuments}
      />
      {conversationId && chat.messagesLoading ? (
        <PageLoader />
      ) : conversationId && chat.messagesError && !chat.messages.length ? (
        <div className="p-6">
          <ErrorState error={chat.messagesError} onRetry={() => void chat.refetchMessages()} />
        </div>
      ) : !conversationId || (!chat.messages.length && !chat.live) ? (
        <Welcome onPick={(text) => void chat.send(text)} />
      ) : (
        <MessageList
          messages={chat.messages}
          live={chat.live}
          busy={chat.streaming}
          onEdit={chat.edit}
          onRegenerate={chat.regenerate}
          onRate={(id, rating) => void chat.rate(id, rating)}
          onSelectVersion={(id) => void chat.switchBranch(id)}
          onRetryLive={chat.retryLast}
        />
      )}
      <ChatInput
        onSend={(text) => void chat.send(text)}
        onStop={() => void chat.stop()}
        streaming={chat.streaming}
        stopping={chat.live?.status === 'stopping'}
        disabled={Boolean(disabledReason)}
        disabledReason={disabledReason}
        footer={
          <>
            {hasDocs ? (
              <div className="flex items-center gap-1.5">
                <Switch id="use-docs" checked={useDocuments} onCheckedChange={setUseDocuments} />
                <Label htmlFor="use-docs" className="text-xs font-normal">
                  <FileText className="size-3.5" /> Answer from {chat.attachedDocuments.length}{' '}
                  document
                  {chat.attachedDocuments.length === 1 ? '' : 's'}
                </Label>
              </div>
            ) : null}
            <UsageIndicator />
            {outOfMessages ? (
              <Link to={ROUTES.pricing} className="underline">
                Upgrade
              </Link>
            ) : null}
          </>
        }
      />
    </div>
  )
}
