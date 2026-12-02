import { Check, Copy, Pencil } from 'lucide-react'
import { useState } from 'react'

import { Button } from '@/components/ui/Button'
import { Textarea } from '@/components/ui/Textarea'
import { BranchNav } from '@/features/chat/components/BranchNav'
import { useCopy } from '@/hooks/useCopy'

interface UserMessageProps {
  id?: string
  content: string
  siblingIds?: string[]
  busy?: boolean
  onEdit?: (messageId: string, content: string) => void
  onSelectVersion?: (messageId: string) => void
}

export function UserMessage({
  id,
  content,
  siblingIds = [],
  busy,
  onEdit,
  onSelectVersion,
}: UserMessageProps) {
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState(content)
  const { copied, copy } = useCopy()

  if (editing && id && onEdit) {
    const save = () => {
      const text = draft.trim()
      if (!text) return
      setEditing(false)
      if (text !== content) onEdit(id, text)
    }
    return (
      <div className="ml-auto w-full max-w-[85%] space-y-2">
        <Textarea
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          autoFocus
          maxLength={32_000}
          className="min-h-24"
          aria-label="Edit message"
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault()
              save()
            }
            if (e.key === 'Escape') setEditing(false)
          }}
        />
        <div className="flex justify-end gap-2">
          <Button variant="ghost" size="sm" onClick={() => setEditing(false)}>
            Cancel
          </Button>
          <Button size="sm" onClick={save} disabled={!draft.trim()}>
            Send
          </Button>
        </div>
      </div>
    )
  }

  return (
    <div className="group flex flex-col items-end gap-1">
      <div className="max-w-[85%] rounded-2xl bg-secondary px-4 py-2.5 whitespace-pre-wrap break-words">
        {content}
      </div>
      <div className="flex items-center gap-1 opacity-100 transition-opacity sm:opacity-0 sm:group-focus-within:opacity-100 sm:group-hover:opacity-100">
        {id && onSelectVersion ? (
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
          aria-label="Copy message"
        >
          {copied ? <Check className="size-3.5" /> : <Copy className="size-3.5" />}
        </Button>
        {id && onEdit ? (
          <Button
            variant="ghost"
            size="icon"
            className="size-7"
            disabled={busy}
            onClick={() => {
              setDraft(content)
              setEditing(true)
            }}
            aria-label="Edit message"
          >
            <Pencil className="size-3.5" />
          </Button>
        ) : null}
      </div>
    </div>
  )
}
