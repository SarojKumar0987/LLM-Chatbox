import { ChevronLeft, ChevronRight } from 'lucide-react'

import { Button } from '@/components/ui/button'

export function BranchNav({
  messageId,
  siblingIds,
  disabled,
  onSelect,
}: {
  messageId: string
  siblingIds: string[]
  disabled?: boolean
  onSelect: (messageId: string) => void
}) {
  if (siblingIds.length < 2) return null
  const index = Math.max(siblingIds.indexOf(messageId), 0)
  const previous = siblingIds[index - 1]
  const next = siblingIds[index + 1]
  return (
    <div className="flex items-center text-xs text-muted-foreground" aria-label="Versions">
      <Button
        variant="ghost"
        size="icon"
        className="size-7"
        disabled={disabled || !previous}
        onClick={() => previous && onSelect(previous)}
        aria-label="Previous version"
      >
        <ChevronLeft className="size-4" />
      </Button>
      <span className="tabular-nums">
        {index + 1} / {siblingIds.length}
      </span>
      <Button
        variant="ghost"
        size="icon"
        className="size-7"
        disabled={disabled || !next}
        onClick={() => next && onSelect(next)}
        aria-label="Next version"
      >
        <ChevronRight className="size-4" />
      </Button>
    </div>
  )
}
