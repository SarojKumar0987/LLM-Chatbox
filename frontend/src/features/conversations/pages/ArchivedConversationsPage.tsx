import { useQuery } from '@apollo/client/react'
import { ArchiveRestore, Trash2 } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'

import { ConfirmDialog } from '@/components/common/ConfirmDialog'
import { DataTable, type TableColumn } from '@/components/common/DataTable'
import { PageHeader } from '@/components/common/PageHeader'
import { Button } from '@/components/ui/Button'
import { PAGE_SIZE, ROUTES } from '@/config/constants'
import { conversationTitle } from '@/features/chat/utils/chatItems'
import { useConversationActions } from '@/features/conversations/hooks/useConversationActions'
import type { ConversationFieldsFragment } from '@/graphql/generated/graphql'
import { ConversationsQuery } from '@/graphql/queries'
import { useDebounce } from '@/hooks/useDebounce'
import { formatDate } from '@/utils/format'

export default function ArchivedConversationsPage() {
  const [search, setSearch] = useState('')
  const [offset, setOffset] = useState(0)
  const q = useDebounce(search.trim())
  const actions = useConversationActions()
  const { data, loading, error, refetch } = useQuery(ConversationsQuery, {
    variables: { q: q || null, archived: true, offset, limit: PAGE_SIZE },
  })

  const columns = useMemo<TableColumn<ConversationFieldsFragment>[]>(
    () => [
      {
        id: 'title',
        header: 'Conversation',
        accessorFn: (c) => conversationTitle(c),
        cell: ({ row }) => (
          <Link
            to={ROUTES.chatConversation(row.original.id)}
            className="underline-offset-2 hover:underline"
          >
            {conversationTitle(row.original)}
          </Link>
        ),
      },
      {
        id: 'last',
        header: 'Last message',
        accessorFn: (c) => c.lastMessageAt ?? c.createdAt,
        cell: ({ row }) => formatDate(row.original.lastMessageAt ?? row.original.createdAt),
      },
      {
        id: 'actions',
        header: '',
        enableSorting: false,
        cell: ({ row }) => (
          <div className="flex justify-end gap-1">
            <Button
              variant="ghost"
              size="sm"
              onClick={() => void actions.unarchive(row.original.id)}
            >
              <ArchiveRestore /> Restore
            </Button>
            <ConfirmDialog
              trigger={
                <Button variant="ghost" size="icon" aria-label="Delete conversation">
                  <Trash2 />
                </Button>
              }
              title="Delete conversation?"
              description="The conversation and its messages will be deleted."
              confirmLabel="Delete"
              destructive
              onConfirm={() => actions.remove(row.original.id)}
            />
          </div>
        ),
      },
    ],
    [actions],
  )

  return (
    <div>
      <PageHeader title="Archived conversations" />
      <DataTable
        columns={columns}
        data={data?.conversations.items ?? []}
        loading={loading}
        error={error}
        onRetry={() => void refetch()}
        getRowId={(c) => c.id}
        search={{
          value: search,
          onChange: (v) => {
            setSearch(v)
            setOffset(0)
          },
          placeholder: 'Search archived chats',
        }}
        emptyTitle="No archived conversations"
        pagination={{
          offset,
          limit: PAGE_SIZE,
          total: data?.conversations.total ?? 0,
          onChange: setOffset,
        }}
      />
    </div>
  )
}
