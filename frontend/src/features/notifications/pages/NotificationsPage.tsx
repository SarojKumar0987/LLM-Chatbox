import { useMutation, useQuery } from '@apollo/client/react'
import { Bell, CheckCheck, Mail, MailOpen } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'

import { EmptyState, ErrorState } from '@/components/common/EmptyState'
import { ListSkeleton } from '@/components/common/Loader'
import { PageHeader } from '@/components/common/PageHeader'
import { PaginationBar } from '@/components/common/DataTable'
import { Button } from '@/components/ui/button'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { PAGE_SIZE } from '@/config/constants'
import {
  MarkAllNotificationsReadMutation,
  MarkNotificationReadMutation,
  MarkNotificationUnreadMutation,
} from '@/graphql/mutations'
import { NotificationsQuery, UnreadCountQuery } from '@/graphql/queries'
import { cn } from '@/lib/utils'
import { errorMessage } from '@/utils/errors'
import { formatRelative } from '@/utils/format'

export default function NotificationsPage() {
  const [unreadOnly, setUnreadOnly] = useState(false)
  const [offset, setOffset] = useState(0)
  const { data, loading, error, refetch } = useQuery(NotificationsQuery, {
    variables: { unreadOnly, offset, limit: PAGE_SIZE },
  })
  const refetchQueries = [NotificationsQuery, UnreadCountQuery]
  const [markRead] = useMutation(MarkNotificationReadMutation, { refetchQueries })
  const [markUnread] = useMutation(MarkNotificationUnreadMutation, { refetchQueries })
  const [markAll, markAllState] = useMutation(MarkAllNotificationsReadMutation, { refetchQueries })

  const items = data?.notifications.items ?? []
  return (
    <div>
      <PageHeader
        title="Notifications"
        actions={
          <Button
            variant="outline"
            size="sm"
            disabled={markAllState.loading}
            onClick={() =>
              markAll().then(
                (r) => toast.success(r.data?.markAllNotificationsRead.message ?? 'Done'),
                (e: unknown) => toast.error(errorMessage(e)),
              )
            }
          >
            <CheckCheck /> Mark all read
          </Button>
        }
      />
      <Tabs
        value={unreadOnly ? 'unread' : 'all'}
        onValueChange={(v) => {
          setUnreadOnly(v === 'unread')
          setOffset(0)
        }}
        className="mb-4"
      >
        <TabsList>
          <TabsTrigger value="all">All</TabsTrigger>
          <TabsTrigger value="unread">Unread</TabsTrigger>
        </TabsList>
      </Tabs>
      {error && !items.length ? (
        <ErrorState error={error} onRetry={() => void refetch()} />
      ) : loading && !items.length ? (
        <ListSkeleton rows={5} />
      ) : !items.length ? (
        <EmptyState icon={Bell} title="No notifications" description="You're all caught up." />
      ) : (
        <ul className="divide-y rounded-lg border">
          {items.map((n) => (
            <li key={n.id} className={cn('flex gap-3 p-4', !n.readAt && 'bg-accent/40')}>
              <div className="min-w-0 flex-1">
                <p className={cn('text-sm', !n.readAt && 'font-medium')}>{n.title}</p>
                {n.body ? <p className="mt-0.5 text-sm text-muted-foreground">{n.body}</p> : null}
                <p className="mt-1 text-xs text-muted-foreground">{formatRelative(n.createdAt)}</p>
              </div>
              <Button
                variant="ghost"
                size="icon"
                aria-label={n.readAt ? 'Mark as unread' : 'Mark as read'}
                onClick={() =>
                  (n.readAt ? markUnread : markRead)({ variables: { id: n.id } }).catch(
                    (e: unknown) => toast.error(errorMessage(e)),
                  )
                }
              >
                {n.readAt ? <Mail /> : <MailOpen />}
              </Button>
            </li>
          ))}
        </ul>
      )}
      {data ? (
        <div className="mt-3">
          <PaginationBar
            offset={offset}
            limit={PAGE_SIZE}
            total={data.notifications.total}
            onChange={setOffset}
          />
        </div>
      ) : null}
    </div>
  )
}
