import { AlertTriangle, Check, Copy, RefreshCw, ThumbsDown, ThumbsUp } from 'lucide-react'
import { memo, useState } from 'react'

import { Button } from '@/components/ui/button'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { BranchNav } from '@/features/chat/components/BranchNav'
import { Markdown } from '@/features/chat/components/Markdown'
import { SourceList, type Citation } from '@/features/chat/components/SourceList'
import { useCopy } from '@/hooks/useCopy'
import { cn } from '@/lib/utils'
import { formatNumber } from '@/utils/format'

interface AssistantMessageProps {
  id?: string
  content: string
  status: 'STREAMING' | 'COMPLETED' | 'CANCELLED' | 'FAILED' | 'LIVE'
  errorMessage?: string | null
  sources?: Citation[]
  siblingIds?: string[]
  inputTokens?: number | null
  outputTokens?: number | null
  busy?: boolean
  onRegenerate?: (messageId: string) => void
  onRate?: (messageId: string, rating: 1 | -1) => void
  onSelectVersion?: (messageId: string) => void
  onRetry?: () => void
}

export function TypingIndicator() {
  return (
    <span className="inline-flex gap-1 py-2" role="status" aria-label="Assistant is typing">
      {[0, 150, 300].map((delay) => (
        <span
          key={delay}
          className="size-1.5 animate-bounce rounded-full bg-muted-foreground"
          style={{ animationDelay: `${delay}ms` }}
        />
      ))}
    </span>
  )
}

function AssistantMessageBase({
  id,
  content,
  status,
  errorMessage,
  sources = [],
  siblingIds = [],
  inputTokens,
  outputTokens,
  busy,
  onRegenerate,
  onRate,
  onSelectVersion,
  onRetry,
}: AssistantMessageProps) {
  const { copied, copy } = useCopy()
  const [rated, setRated] = useState<1 | -1 | null>(null)
  const live = status === 'LIVE' || status === 'STREAMING'
  const failed = status === 'FAILED'

  return (
    <div className="group flex flex-col gap-1">
      {content ? <Markdown content={content} /> : live ? <TypingIndicator /> : null}
      {status === 'CANCELLED' ? <p className="text-xs text-muted-foreground">Stopped</p> : null}
      {failed ? (
        <div
          role="alert"
          className="mt-1 flex items-center gap-2 rounded-md bg-destructive/10 px-3 py-2 text-sm text-destructive"
        >
          <AlertTriangle className="size-4 shrink-0" />
          <span className="flex-1">{errorMessage || 'The model failed to respond.'}</span>
          {onRetry ? (
            <Button size="sm" variant="outline" onClick={onRetry}>
              Retry
            </Button>
          ) : id && onRegenerate ? (
            <Button size="sm" variant="outline" onClick={() => onRegenerate(id)} disabled={busy}>
              Retry
            </Button>
          ) : null}
        </div>
      ) : null}
      <SourceList sources={sources} />
      {!live && id ? (
        <div className="mt-1 flex items-center gap-0.5 text-muted-foreground opacity-100 transition-opacity sm:opacity-0 sm:group-focus-within:opacity-100 sm:group-hover:opacity-100">
          {onSelectVersion ? (
            <BranchNav
              messageId={id}
              siblingIds={siblingIds}
              disabled={busy}
              onSelect={onSelectVersion}
            />
          ) : null}
          <Button
            variant="ghost"
            size="icon"
            className="size-7"
            onClick={() => void copy(content)}
            aria-label="Copy response"
          >
            {copied ? <Check className="size-3.5" /> : <Copy className="size-3.5" />}
          </Button>
          {onRate ? (
            <>
              <Button
                variant="ghost"
                size="icon"
                className={cn('size-7', rated === 1 && 'text-foreground')}
                aria-pressed={rated === 1}
                onClick={() => {
                  setRated(1)
                  onRate(id, 1)
                }}
                aria-label="Good response"
              >
                <ThumbsUp className="size-3.5" />
              </Button>
              <Button
                variant="ghost"
                size="icon"
                className={cn('size-7', rated === -1 && 'text-foreground')}
                aria-pressed={rated === -1}
                onClick={() => {
                  setRated(-1)
                  onRate(id, -1)
                }}
                aria-label="Bad response"
              >
                <ThumbsDown className="size-3.5" />
              </Button>
            </>
          ) : null}
          {onRegenerate ? (
            <Button
              variant="ghost"
              size="icon"
              className="size-7"
              disabled={busy}
              onClick={() => onRegenerate(id)}
              aria-label="Regenerate response"
            >
              <RefreshCw className="size-3.5" />
            </Button>
          ) : null}
          {inputTokens || outputTokens ? (
            <Tooltip>
              <TooltipTrigger asChild>
                <span className="ml-1 cursor-default text-xs tabular-nums" tabIndex={0}>
                  {formatNumber((inputTokens ?? 0) + (outputTokens ?? 0))} tokens
                </span>
              </TooltipTrigger>
              <TooltipContent>
                {formatNumber(inputTokens)} in · {formatNumber(outputTokens)} out
              </TooltipContent>
            </Tooltip>
          ) : null}
        </div>
      ) : null}
    </div>
  )
}

export const AssistantMessage = memo(AssistantMessageBase)
