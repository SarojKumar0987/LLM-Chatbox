import { useVirtualizer } from '@tanstack/react-virtual'
import { ArrowDown } from 'lucide-react'
import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react'

import { Button } from '@/components/ui/Button'
import { AssistantMessage } from '@/features/chat/components/AssistantMessage'
import { UserMessage } from '@/features/chat/components/UserMessage'
import { buildItems, citations, type Item } from '@/features/chat/utils/chatItems'
import type { MessageFieldsFragment } from '@/graphql/generated/graphql'
import type { LiveReply } from '@/stores/chatStore'

const VIRTUALIZE_AFTER = 40
const NEAR_BOTTOM_PX = 80

interface MessageListProps {
  messages: MessageFieldsFragment[]
  live: LiveReply | undefined
  busy: boolean
  onEdit: (messageId: string, content: string) => void
  onRegenerate: (messageId: string) => void
  onRate: (messageId: string, rating: 1 | -1) => void
  onSelectVersion: (messageId: string) => void
  onRetryLive: () => void
}

export function MessageList(props: MessageListProps) {
  const { messages, live, busy } = props
  const items = useMemo(() => buildItems(messages, live), [messages, live])
  const scrollRef = useRef<HTMLDivElement>(null)
  const [atBottom, setAtBottom] = useState(true)
  const virtual = items.length > VIRTUALIZE_AFTER

  // eslint-disable-next-line react-hooks/incompatible-library -- only measures DOM; nothing memoized depends on it
  const virtualizer = useVirtualizer({
    count: virtual ? items.length : 0,
    getScrollElement: () => scrollRef.current,
    estimateSize: () => 160,
    overscan: 6,
  })

  const scrollToBottom = useCallback(
    (behavior: ScrollBehavior = 'auto') => {
      const element = scrollRef.current
      if (!element) return
      if (virtual) virtualizer.scrollToIndex(items.length - 1, { align: 'end' })
      element.scrollTo({ top: element.scrollHeight, behavior })
    },
    [items.length, virtual, virtualizer],
  )

  useLayoutEffect(() => {
    if (atBottom) scrollToBottom()
  }, [items.length, live?.text, atBottom, scrollToBottom])

  const firstKey = items[0]?.key
  useEffect(() => {
    setAtBottom(true)
  }, [firstKey])

  const onScroll = () => {
    const element = scrollRef.current
    if (!element) return
    setAtBottom(element.scrollHeight - element.scrollTop - element.clientHeight < NEAR_BOTTOM_PX)
  }

  const renderItem = (item: Item): ReactNode => {
    if (item.kind === 'user') {
      return (
        <UserMessage
          id={item.message?.id}
          content={item.text}
          siblingIds={item.message?.siblingIds}
          busy={busy}
          onEdit={item.message ? props.onEdit : undefined}
          onSelectVersion={item.message ? props.onSelectVersion : undefined}
        />
      )
    }
    if (item.live) {
      const reply = item.live
      return (
        <AssistantMessage
          content={reply.text}
          status={reply.status === 'error' ? 'FAILED' : 'LIVE'}
          errorMessage={reply.error}
          sources={reply.sources.map((s) => ({ ...s, key: `live-${s.index}` }))}
          onRetry={reply.status === 'error' ? props.onRetryLive : undefined}
        />
      )
    }
    const m = item.message
    if (!m) return null
    return (
      <AssistantMessage
        id={m.id}
        content={m.content}
        status={m.status}
        errorMessage={m.errorMessage}
        sources={citations(m)}
        siblingIds={m.siblingIds}
        inputTokens={m.inputTokens}
        outputTokens={m.outputTokens}
        busy={busy}
        onRegenerate={props.onRegenerate}
        onRate={props.onRate}
        onSelectVersion={props.onSelectVersion}
      />
    )
  }

  return (
    <div className="relative min-h-0 flex-1">
      <div
        ref={scrollRef}
        onScroll={onScroll}
        className="h-full overflow-y-auto"
        role="log"
        aria-live="polite"
        aria-label="Conversation"
      >
        <div className="mx-auto w-full max-w-3xl px-4 py-6">
          {virtual ? (
            <div style={{ height: virtualizer.getTotalSize(), position: 'relative' }}>
              {virtualizer.getVirtualItems().map((row) => {
                const item = items[row.index]
                if (!item) return null
                return (
                  <div
                    key={item.key}
                    data-index={row.index}
                    ref={virtualizer.measureElement}
                    className="absolute top-0 left-0 w-full pb-6"
                    style={{ transform: `translateY(${row.start}px)` }}
                  >
                    {renderItem(item)}
                  </div>
                )
              })}
            </div>
          ) : (
            <div className="space-y-6">
              {items.map((item) => (
                <div key={item.key}>{renderItem(item)}</div>
              ))}
            </div>
          )}
        </div>
      </div>
      {!atBottom ? (
        <Button
          variant="outline"
          size="icon"
          className="absolute bottom-3 left-1/2 -translate-x-1/2 rounded-full shadow"
          onClick={() => {
            setAtBottom(true)
            scrollToBottom('smooth')
          }}
          aria-label="Scroll to latest message"
        >
          <ArrowDown />
        </Button>
      ) : null}
    </div>
  )
}
