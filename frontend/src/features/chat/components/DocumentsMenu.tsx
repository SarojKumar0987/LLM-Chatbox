import { useMutation, useQuery } from '@apollo/client/react'
import { FileText, Paperclip, X } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { toast } from 'sonner'

import { Spinner } from '@/components/common/Loader'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/Popover'
import { ROUTES } from '@/config/constants'
import type { DocumentFieldsFragment } from '@/graphql/generated/graphql'
import { AttachDocumentMutation, DetachDocumentMutation } from '@/graphql/mutations'
import { ConversationDocumentsQuery, DocumentsQuery } from '@/graphql/queries'
import { useDebounce } from '@/hooks/useDebounce'
import { errorMessage } from '@/utils/errors'

export function DocumentsMenu({
  conversationId,
  attached,
}: {
  conversationId: string
  attached: DocumentFieldsFragment[]
}) {
  const [open, setOpen] = useState(false)
  const [search, setSearch] = useState('')
  const debounced = useDebounce(search)
  const ready = useQuery(DocumentsQuery, {
    variables: {
      search: debounced || null,
      status: ['READY'],
      sortBy: 'CREATED_AT',
      descending: true,
      offset: 0,
      limit: 20,
    },
    skip: !open,
  })
  const refetchQueries = [ConversationDocumentsQuery]
  const [attach, attachState] = useMutation(AttachDocumentMutation, { refetchQueries })
  const [detach] = useMutation(DetachDocumentMutation, { refetchQueries })
  const attachedIds = new Set(attached.map((d) => d.id))
  const available = (ready.data?.documents.items ?? []).filter((d) => !attachedIds.has(d.id))

  const run = (action: Promise<unknown>) =>
    action.catch((e: unknown) => toast.error(errorMessage(e)))

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button variant="ghost" size="sm" aria-label="Conversation documents">
          <Paperclip />
          {attached.length ? <span className="tabular-nums">{attached.length}</span> : null}
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-80 space-y-3">
        <div>
          <p className="mb-1 text-sm font-medium">Attached documents</p>
          {attached.length ? (
            <ul className="space-y-1">
              {attached.map((d) => (
                <li key={d.id} className="flex items-center gap-2 text-sm">
                  <FileText className="size-4 shrink-0 text-muted-foreground" />
                  <span className="min-w-0 flex-1 truncate">{d.fileName}</span>
                  <Button
                    variant="ghost"
                    size="icon"
                    className="size-7"
                    aria-label={`Detach ${d.fileName}`}
                    onClick={() =>
                      void run(detach({ variables: { conversationId, documentId: d.id } }))
                    }
                  >
                    <X className="size-3.5" />
                  </Button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-xs text-muted-foreground">
              None. Replies then use your general knowledge unless you attach documents.
            </p>
          )}
        </div>
        <div className="space-y-2 border-t pt-3">
          <Input
            type="search"
            placeholder="Find a ready document"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            aria-label="Find a document"
          />
          {ready.loading && !ready.data ? (
            <Spinner />
          ) : available.length ? (
            <ul className="max-h-48 space-y-1 overflow-y-auto">
              {available.map((d) => (
                <li key={d.id}>
                  <button
                    type="button"
                    disabled={attachState.loading}
                    onClick={() =>
                      void run(attach({ variables: { conversationId, documentId: d.id } }))
                    }
                    className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm hover:bg-accent"
                  >
                    <FileText className="size-4 shrink-0 text-muted-foreground" />
                    <span className="truncate">{d.fileName}</span>
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-xs text-muted-foreground">
              No other ready documents.{' '}
              <Link to={ROUTES.documents} className="underline">
                Upload one
              </Link>
            </p>
          )}
        </div>
      </PopoverContent>
    </Popover>
  )
}
