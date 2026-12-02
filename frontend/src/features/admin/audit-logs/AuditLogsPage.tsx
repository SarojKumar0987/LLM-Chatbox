import { useQuery } from '@apollo/client/react'
import { Eye } from 'lucide-react'
import { useMemo, useState } from 'react'

import { DataTable, type TableColumn } from '@/components/common/DataTable'
import { PageHeader } from '@/components/common/PageHeader'
import { Button } from '@/components/ui/Button'
import { Checkbox } from '@/components/ui/Checkbox'
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/Dialog'
import { Input } from '@/components/ui/Input'
import { Label } from '@/components/ui/Label'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/Tabs'
import { JsonView } from '@/features/admin/components/AdminControls'
import type {
  ApiLogsQuery as ApiResult,
  AuditLogsQuery as AuditResult,
} from '@/graphql/generated/graphql'
import { ApiLogsQuery, AuditLogsQuery } from '@/graphql/queries/admin'
import { useDebounce } from '@/hooks/useDebounce'
import { cn } from '@/utils/cn'
import { downloadCsv } from '@/utils/csv'
import { formatDateTime, humanize } from '@/utils/format'

type AuditRow = AuditResult['auditLogs']['items'][number]
type ApiRow = ApiResult['apiLogs']['items'][number]
const LIMIT = 50

function AuditDetails({ row }: { row: AuditRow }) {
  return (
    <Dialog>
      <DialogTrigger asChild>
        <Button variant="ghost" size="icon" aria-label="View details">
          <Eye />
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>
            {humanize(row.action)} · {row.entityType}
          </DialogTitle>
        </DialogHeader>
        <dl className="grid grid-cols-[8rem_1fr] gap-2 text-sm">
          <dt className="text-muted-foreground">When</dt>
          <dd>{formatDateTime(row.createdAt)}</dd>
          <dt className="text-muted-foreground">Actor</dt>
          <dd>{row.actor?.email ?? 'System'}</dd>
          <dt className="text-muted-foreground">Resource</dt>
          <dd className="break-all">{row.entityId ?? '—'}</dd>
          <dt className="text-muted-foreground">Request id</dt>
          <dd className="break-all font-mono text-xs">{row.requestId ?? '—'}</dd>
          <dt className="text-muted-foreground">IP</dt>
          <dd>{row.ipAddress ?? '—'}</dd>
        </dl>
        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <p className="mb-1 text-sm font-medium">Before</p>
            <JsonView value={row.oldValues} />
          </div>
          <div>
            <p className="mb-1 text-sm font-medium">After</p>
            <JsonView value={row.newValues} />
          </div>
        </div>
        <p className="text-xs text-muted-foreground">
          Sensitive values are masked by the server. Audit records can’t be edited or deleted.
        </p>
      </DialogContent>
    </Dialog>
  )
}

function AuditTab() {
  const [search, setSearch] = useState('')
  const [requestId, setRequestId] = useState('')
  const [offset, setOffset] = useState(0)
  const q = useDebounce(search.trim())
  const rid = useDebounce(requestId.trim())
  const { data, loading, error, refetch } = useQuery(AuditLogsQuery, {
    variables: { filter: { search: q || null, requestId: rid || null }, offset, limit: LIMIT },
  })
  const items = data?.auditLogs.items ?? []
  const columns = useMemo<TableColumn<AuditRow>[]>(
    () => [
      {
        id: 'when',
        header: 'When',
        accessorFn: (r) => r.createdAt,
        cell: ({ row }) => formatDateTime(row.original.createdAt),
      },
      {
        id: 'actor',
        header: 'Actor',
        accessorFn: (r) => r.actor?.email ?? '',
        cell: ({ row }) => row.original.actor?.email ?? 'System',
      },
      {
        id: 'action',
        header: 'Action',
        accessorFn: (r) => r.action,
        cell: ({ row }) => humanize(row.original.action),
      },
      {
        id: 'resource',
        header: 'Resource',
        accessorFn: (r) => r.entityType,
        cell: ({ row }) => (
          <span>
            {row.original.entityType}{' '}
            <code className="text-xs text-muted-foreground">
              {row.original.entityId?.slice(0, 8)}
            </code>
          </span>
        ),
      },
      {
        id: 'details',
        header: '',
        enableSorting: false,
        cell: ({ row }) => <AuditDetails row={row.original} />,
      },
    ],
    [],
  )
  return (
    <DataTable
      columns={columns}
      data={items}
      loading={loading}
      error={error}
      onRetry={() => void refetch()}
      getRowId={(r) => r.id}
      search={{
        value: search,
        onChange: (v) => {
          setSearch(v)
          setOffset(0)
        },
        placeholder: 'Action, type or id',
      }}
      toolbar={
        <Input
          className="w-56"
          placeholder="Request id"
          aria-label="Request id"
          value={requestId}
          onChange={(e) => {
            setRequestId(e.target.value)
            setOffset(0)
          }}
        />
      }
      onExport={() =>
        downloadCsv(
          'audit-log.csv',
          ['when', 'actor', 'action', 'entity_type', 'entity_id', 'request_id', 'ip'],
          items.map((r) => [
            r.createdAt,
            r.actor?.email,
            r.action,
            r.entityType,
            r.entityId,
            r.requestId,
            r.ipAddress,
          ]),
        )
      }
      pagination={{ offset, limit: LIMIT, total: data?.auditLogs.total ?? 0, onChange: setOffset }}
    />
  )
}

function ApiTab() {
  const [path, setPath] = useState('')
  const [errorsOnly, setErrorsOnly] = useState(false)
  const [offset, setOffset] = useState(0)
  const p = useDebounce(path.trim())
  const { data, loading, error, refetch } = useQuery(ApiLogsQuery, {
    variables: { filter: { path: p || null, errorsOnly }, offset, limit: LIMIT },
  })
  const items = data?.apiLogs.items ?? []
  const columns = useMemo<TableColumn<ApiRow>[]>(
    () => [
      {
        id: 'when',
        header: 'When',
        accessorFn: (r) => r.createdAt,
        cell: ({ row }) => formatDateTime(row.original.createdAt),
      },
      {
        id: 'request',
        header: 'Request',
        accessorFn: (r) => r.path,
        cell: ({ row }) => (
          <code className="text-xs">
            {row.original.method} {row.original.path}
          </code>
        ),
      },
      {
        id: 'status',
        header: 'Status',
        accessorFn: (r) => r.statusCode,
        cell: ({ row }) => (
          <span
            className={cn(
              'tabular-nums',
              row.original.statusCode >= 500
                ? 'text-destructive'
                : row.original.statusCode >= 400
                  ? 'text-warning'
                  : '',
            )}
          >
            {row.original.statusCode}
          </span>
        ),
      },
      { id: 'duration', header: 'ms', accessorFn: (r) => r.durationMs },
      {
        id: 'user',
        header: 'User',
        accessorFn: (r) => r.user?.email ?? '',
        cell: ({ row }) => row.original.user?.email ?? '—',
      },
      {
        id: 'rid',
        header: 'Request id',
        enableSorting: false,
        cell: ({ row }) => (
          <code className="text-xs text-muted-foreground">
            {row.original.requestId?.slice(0, 12)}
          </code>
        ),
      },
    ],
    [],
  )
  return (
    <DataTable
      columns={columns}
      data={items}
      loading={loading}
      error={error}
      onRetry={() => void refetch()}
      getRowId={(r) => r.id}
      search={{
        value: path,
        onChange: (v) => {
          setPath(v)
          setOffset(0)
        },
        placeholder: 'Path contains',
      }}
      toolbar={
        <Label className="font-normal">
          <Checkbox
            checked={errorsOnly}
            onCheckedChange={(v) => {
              setErrorsOnly(v === true)
              setOffset(0)
            }}
          />{' '}
          Errors only
        </Label>
      }
      emptyTitle="No API logs"
      emptyDescription="Requests are stored when the backend runs with API_LOG_TO_DB=true."
      onExport={() =>
        downloadCsv(
          'api-log.csv',
          ['when', 'method', 'path', 'status', 'duration_ms', 'user', 'request_id'],
          items.map((r) => [
            r.createdAt,
            r.method,
            r.path,
            r.statusCode,
            r.durationMs,
            r.user?.email,
            r.requestId,
          ]),
        )
      }
      pagination={{ offset, limit: LIMIT, total: data?.apiLogs.total ?? 0, onChange: setOffset }}
    />
  )
}

export default function AuditLogsPage() {
  return (
    <div>
      <PageHeader
        title="Audit & API logs"
        description="Read-only. Who did what, and every API request when request logging is on."
      />
      <Tabs defaultValue="audit">
        <TabsList className="mb-4">
          <TabsTrigger value="audit">Audit trail</TabsTrigger>
          <TabsTrigger value="api">API requests</TabsTrigger>
        </TabsList>
        <TabsContent value="audit">
          <AuditTab />
        </TabsContent>
        <TabsContent value="api">
          <ApiTab />
        </TabsContent>
      </Tabs>
    </div>
  )
}
