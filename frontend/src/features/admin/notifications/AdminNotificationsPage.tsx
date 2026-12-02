import { useMutation, useQuery } from '@apollo/client/react'
import { Megaphone, Send } from 'lucide-react'
import { useMemo, useRef, useState } from 'react'

import { DataTable, type TableColumn } from '@/components/common/DataTable'
import { PageHeader } from '@/components/common/PageHeader'
import { Button } from '@/components/ui/Button'
import { Checkbox } from '@/components/ui/Checkbox'
import { Input } from '@/components/ui/Input'
import { Label } from '@/components/ui/Label'
import { Textarea } from '@/components/ui/Textarea'
import { PAGE_SIZE } from '@/config/constants'
import { Field, FormDialog } from '@/features/admin/components/AdminControls'
import { orNull, runAction } from '@/features/admin/utils/adminActions'
import type { AdminNotificationsQuery as Result } from '@/graphql/generated/graphql'
import { SendBulkNotificationMutation, SendNotificationMutation } from '@/graphql/mutations/admin'
import { AdminNotificationsQuery } from '@/graphql/queries/admin'
import { useDebounce } from '@/hooks/useDebounce'
import { formatDateTime } from '@/utils/format'

type Row = Result['adminNotifications']['items'][number]
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i

function MessageFields({
  title,
  body,
  onTitle,
  onBody,
}: {
  title: string
  body: string
  onTitle: (v: string) => void
  onBody: (v: string) => void
}) {
  return (
    <>
      <Field label="Title" htmlFor="n-title">
        <Input
          id="n-title"
          value={title}
          onChange={(e) => onTitle(e.target.value)}
          maxLength={255}
        />
      </Field>
      <Field label="Message" htmlFor="n-body">
        <Textarea
          id="n-body"
          value={body}
          onChange={(e) => onBody(e.target.value)}
          maxLength={5000}
          rows={4}
        />
      </Field>
    </>
  )
}

function SendOne() {
  const [send] = useMutation(SendNotificationMutation, {
    refetchQueries: [AdminNotificationsQuery],
  })
  const [userId, setUserId] = useState('')
  const [title, setTitle] = useState('')
  const [body, setBody] = useState('')
  return (
    <FormDialog
      trigger={
        <Button variant="outline">
          <Send /> Send to a user
        </Button>
      }
      title="Send a notification"
      submitLabel="Send"
      submitDisabled={!UUID.test(userId.trim()) || !title.trim()}
      onSubmit={() =>
        runAction(
          () =>
            send({
              variables: {
                userId: userId.trim(),
                input: { title: title.trim(), body: orNull(body), type: 'announcement' },
              },
            }),
          'Notification sent',
        )
      }
    >
      <Field
        label="User id"
        htmlFor="n-user"
        hint="Copy it from Users (CSV export) or the audit log"
      >
        <Input id="n-user" value={userId} onChange={(e) => setUserId(e.target.value)} />
      </Field>
      <MessageFields title={title} body={body} onTitle={setTitle} onBody={setBody} />
    </FormDialog>
  )
}

function SendBulk() {
  const [send] = useMutation(SendBulkNotificationMutation, {
    refetchQueries: [AdminNotificationsQuery],
  })
  const [title, setTitle] = useState('')
  const [body, setBody] = useState('')
  const [role, setRole] = useState('')
  const [planCode, setPlanCode] = useState('')
  const [verifiedOnly, setVerifiedOnly] = useState(false)
  const key = useRef(crypto.randomUUID())
  return (
    <FormDialog
      trigger={
        <Button>
          <Megaphone /> Broadcast
        </Button>
      }
      title="Broadcast a notification"
      description="Goes to every active user matching the audience (empty filters = everyone)."
      submitLabel="Send to audience"
      submitDisabled={!title.trim()}
      onOpenChange={(open) => {
        if (open) key.current = crypto.randomUUID()
      }}
      onSubmit={() =>
        runAction(async () => {
          const result = await send({
            variables: {
              input: { title: title.trim(), body: orNull(body), type: 'announcement' },
              audience: { role: orNull(role), planCode: orNull(planCode), verifiedOnly },
              idempotencyKey: key.current,
            },
          })
          return result.data?.sendBulkNotification.created
        }, 'Broadcast sent')
      }
    >
      <MessageFields title={title} body={body} onTitle={setTitle} onBody={setBody} />
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Role (optional)" htmlFor="n-role">
          <Input
            id="n-role"
            value={role}
            onChange={(e) => setRole(e.target.value)}
            placeholder="e.g. user"
          />
        </Field>
        <Field label="Plan code (optional)" htmlFor="n-plan">
          <Input
            id="n-plan"
            value={planCode}
            onChange={(e) => setPlanCode(e.target.value)}
            placeholder="e.g. monthly"
          />
        </Field>
      </div>
      <Label className="font-normal">
        <Checkbox checked={verifiedOnly} onCheckedChange={(v) => setVerifiedOnly(v === true)} />{' '}
        Verified users only
      </Label>
    </FormDialog>
  )
}

export default function AdminNotificationsPage() {
  const [search, setSearch] = useState('')
  const [offset, setOffset] = useState(0)
  const q = useDebounce(search.trim())
  const { data, loading, error, refetch } = useQuery(AdminNotificationsQuery, {
    variables: { filter: { search: q || null, unreadOnly: false }, offset, limit: PAGE_SIZE },
  })
  const columns = useMemo<TableColumn<Row>[]>(
    () => [
      {
        id: 'date',
        header: 'Sent',
        accessorFn: (n) => n.createdAt,
        cell: ({ row }) => formatDateTime(row.original.createdAt),
      },
      {
        id: 'user',
        header: 'User',
        accessorFn: (n) => n.user?.email ?? '',
        cell: ({ row }) => row.original.user?.email ?? '—',
      },
      {
        id: 'title',
        header: 'Notification',
        accessorFn: (n) => n.title,
        cell: ({ row }) => (
          <div className="max-w-md">
            <p className="font-medium">{row.original.title}</p>
            {row.original.body ? (
              <p className="line-clamp-2 text-xs text-muted-foreground">{row.original.body}</p>
            ) : null}
          </div>
        ),
      },
      { id: 'type', header: 'Type', accessorFn: (n) => n.type },
      {
        id: 'read',
        header: 'Read',
        accessorFn: (n) => n.readAt ?? '',
        cell: ({ row }) => (row.original.readAt ? formatDateTime(row.original.readAt) : 'Unread'),
      },
    ],
    [],
  )
  return (
    <div>
      <PageHeader
        title="Notifications"
        actions={
          <>
            <SendOne />
            <SendBulk />
          </>
        }
      />
      <DataTable
        columns={columns}
        data={data?.adminNotifications.items ?? []}
        loading={loading}
        error={error}
        onRetry={() => void refetch()}
        getRowId={(n) => n.id}
        search={{
          value: search,
          onChange: (v) => {
            setSearch(v)
            setOffset(0)
          },
          placeholder: 'Search title or text',
        }}
        pagination={{
          offset,
          limit: PAGE_SIZE,
          total: data?.adminNotifications.total ?? 0,
          onChange: setOffset,
        }}
      />
    </div>
  )
}
