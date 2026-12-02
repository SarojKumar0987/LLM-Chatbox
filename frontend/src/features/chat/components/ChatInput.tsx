import { ArrowUp, Square } from 'lucide-react'
import { useEffect, useRef, useState, type ReactNode } from 'react'

import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

export const MAX_MESSAGE_CHARS = 32_000

interface ChatInputProps {
  onSend: (text: string) => void
  onStop: () => void
  streaming: boolean
  stopping?: boolean
  disabled?: boolean
  disabledReason?: string
  footer?: ReactNode
  autoFocus?: boolean
}

export function ChatInput({
  onSend,
  onStop,
  streaming,
  stopping,
  disabled,
  disabledReason,
  footer,
  autoFocus = true,
}: ChatInputProps) {
  const [text, setText] = useState('')
  const ref = useRef<HTMLTextAreaElement>(null)

  useEffect(() => {
    const element = ref.current
    if (!element) return
    element.style.height = 'auto'
    element.style.height = `${Math.min(element.scrollHeight, 240)}px`
  }, [text])

  const canSend = !streaming && !disabled && text.trim().length > 0
  const submit = () => {
    if (!canSend) return
    onSend(text.trim())
    setText('')
  }

  return (
    <div className="mx-auto w-full max-w-3xl px-4 pb-4">
      <form
        className={cn(
          'rounded-2xl border bg-background shadow-sm focus-within:ring-2 focus-within:ring-ring/40',
          disabled && 'opacity-70',
        )}
        onSubmit={(e) => {
          e.preventDefault()
          submit()
        }}
      >
        <label htmlFor="chat-input" className="sr-only">
          Message
        </label>
        <textarea
          id="chat-input"
          ref={ref}
          rows={1}
          value={text}
          autoFocus={autoFocus}
          maxLength={MAX_MESSAGE_CHARS}
          disabled={disabled}
          placeholder={disabled ? disabledReason : 'Message the assistant…'}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault()
              submit()
            }
          }}
          className="block max-h-60 w-full resize-none bg-transparent px-4 pt-3 pb-1 text-[0.95rem] outline-none placeholder:text-muted-foreground"
        />
        <div className="flex items-center gap-2 px-2 pb-2">
          <div className="flex min-w-0 flex-1 flex-wrap items-center gap-2 text-xs text-muted-foreground">
            {footer}
          </div>
          {text.length > MAX_MESSAGE_CHARS * 0.9 ? (
            <span className="text-xs text-muted-foreground tabular-nums">
              {text.length}/{MAX_MESSAGE_CHARS}
            </span>
          ) : null}
          {streaming ? (
            <Button
              type="button"
              size="icon"
              variant="secondary"
              className="rounded-full"
              onClick={onStop}
              disabled={stopping}
              aria-label="Stop generating"
            >
              <Square className="size-3.5 fill-current" />
            </Button>
          ) : (
            <Button
              type="submit"
              size="icon"
              className="rounded-full"
              disabled={!canSend}
              aria-label="Send message"
            >
              <ArrowUp />
            </Button>
          )}
        </div>
      </form>
      <p className="mt-2 text-center text-xs text-muted-foreground">
        AI replies can be wrong. Check important information.
      </p>
    </div>
  )
}
