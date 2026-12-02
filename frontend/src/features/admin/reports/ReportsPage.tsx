import { useApolloClient } from '@apollo/client/react'
import type { TypedDocumentNode } from '@apollo/client'
import { Download } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'

import { Spinner } from '@/components/common/Loader'
import { PageHeader } from '@/components/common/PageHeader'
import { Button } from '@/components/ui/Button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card'
import { Input } from '@/components/ui/Input'
import { Label } from '@/components/ui/Label'
import { PERMISSIONS } from '@/config/constants'
import {
  AdminInvoicesQuery,
  AdminPaymentsQuery,
  AdminSubscriptionsQuery,
  AdminUsersQuery,
  AuditLogsQuery,
} from '@/graphql/queries/admin'
import { useAuthStore, hasPermission } from '@/stores/authStore'
import { downloadCsv } from '@/utils/csv'
import { errorMessage } from '@/utils/errors'

/** The backend has no report-export operation, so reports are built here from the paged
 * admin queries (up to MAX_ROWS rows) and downloaded as CSV. */
const MAX_ROWS = 5000
const PAGE = 100

interface PageResult<T> {
  items: T[]
  total: number
}

async function collect<T>(
  fetchPage: (offset: number) => Promise<PageResult<T>>,
): Promise<{ rows: T[]; truncated: boolean }> {
  const rows: T[] = []
  let total = Infinity
  for (let offset = 0; offset < Math.min(total, MAX_ROWS); offset += PAGE) {
    const page = await fetchPage(offset)
    total = page.total
    rows.push(...page.items)
    if (!page.items.length) break
  }
  return { rows, truncated: total > MAX_ROWS }
}

interface Report {
  key: string
  title: string
  description: string
  permission: string
  run: (since: string | null, until: string | null) => Promise<boolean>
}

export default function ReportsPage() {
  const client = useApolloClient()
  const user = useAuthStore((s) => s.user)
  const [since, setSince] = useState('')
  const [until, setUntil] = useState('')
  const [running, setRunning] = useState<string | null>(null)

  async function query<D, V extends Record<string, unknown>>(
    doc: TypedDocumentNode<D, V>,
    variables: V,
  ): Promise<D> {
    const result = await client.query({
      query: doc,
      variables,
      fetchPolicy: 'network-only',
    } as Parameters<typeof client.query<D, V>>[0])
    if (!result.data) throw new Error('No data')
    return result.data as D
  }

  const reports: Report[] = [
    {
      key: 'payments',
      title: 'Payments & revenue',
      description: 'Every payment in the period with amount, refunds, gateway and status.',
      permission: PERMISSIONS.paymentsRead,
      run: async (s, u) => {
        const { rows, truncated } = await collect(
          async (offset) =>
            (await query(AdminPaymentsQuery, { since: s, until: u, offset, limit: PAGE }))
              .adminPayments,
        )
        downloadCsv(
          'payments-report.csv',
          ['date', 'user', 'amount', 'refunded', 'currency', 'purpose', 'gateway', 'status'],
          rows.map((p) => [
            p.createdAt,
            p.user?.email,
            p.amount,
            p.amountRefunded,
            p.currency,
            p.purpose,
            p.provider,
            p.status,
          ]),
        )
        return truncated
      },
    },
    {
      key: 'invoices',
      title: 'Invoices & credit notes',
      description: 'Tax documents issued in the period.',
      permission: PERMISSIONS.paymentsRead,
      run: async (s, u) => {
        const { rows, truncated } = await collect(
          async (offset) =>
            (
              await query(AdminInvoicesQuery, {
                filter: { since: s, until: u },
                offset,
                limit: PAGE,
              })
            ).adminInvoices,
        )
        downloadCsv(
          'invoices-report.csv',
          ['number', 'type', 'issued', 'taxable', 'tax', 'total', 'currency', 'status'],
          rows.map((i) => [
            i.invoiceNumber,
            i.kind,
            i.issuedAt,
            i.amount,
            i.taxAmount,
            i.totalAmount,
            i.currency,
            i.status,
          ]),
        )
        return truncated
      },
    },
    {
      key: 'subscriptions',
      title: 'Subscriptions',
      description: 'All subscriptions (the period filter doesn’t apply).',
      permission: PERMISSIONS.subscriptionsRead,
      run: async () => {
        const { rows, truncated } = await collect(
          async (offset) =>
            (await query(AdminSubscriptionsQuery, { filter: null, offset, limit: PAGE }))
              .adminSubscriptions,
        )
        downloadCsv(
          'subscriptions-report.csv',
          ['user', 'plan', 'status', 'price', 'currency', 'period_end', 'auto_renew', 'created'],
          rows.map((r) => [
            r.user?.email,
            r.plan.code,
            r.status,
            r.price,
            r.currency,
            r.currentPeriodEnd,
            r.autoRenew,
            r.createdAt,
          ]),
        )
        return truncated
      },
    },
    {
      key: 'users',
      title: 'Users',
      description: 'All accounts with role and status (the period filter doesn’t apply).',
      permission: PERMISSIONS.usersRead,
      run: async () => {
        const { rows, truncated } = await collect(
          async (offset) =>
            (await query(AdminUsersQuery, { filter: null, sort: null, offset, limit: PAGE })).users,
        )
        downloadCsv(
          'users-report.csv',
          ['email', 'name', 'role', 'active', 'verified', 'last_login', 'joined'],
          rows.map((r) => [
            r.email,
            r.fullName,
            r.role?.name,
            r.isActive,
            r.isVerified,
            r.lastLoginAt,
            r.createdAt,
          ]),
        )
        return truncated
      },
    },
    {
      key: 'audit',
      title: 'Audit trail',
      description: 'Administrative actions in the period.',
      permission: PERMISSIONS.logsRead,
      run: async (s, u) => {
        const { rows, truncated } = await collect(
          async (offset) =>
            (await query(AuditLogsQuery, { filter: { since: s, until: u }, offset, limit: PAGE }))
              .auditLogs,
        )
        downloadCsv(
          'audit-report.csv',
          ['when', 'actor', 'action', 'entity_type', 'entity_id', 'request_id'],
          rows.map((r) => [
            r.createdAt,
            r.actor?.email,
            r.action,
            r.entityType,
            r.entityId,
            r.requestId,
          ]),
        )
        return truncated
      },
    },
  ]

  const run = async (report: Report) => {
    setRunning(report.key)
    try {
      const truncated = await report.run(
        since ? new Date(since).toISOString() : null,
        until ? new Date(`${until}T23:59:59`).toISOString() : null,
      )
      toast.success(
        truncated
          ? `Exported the first ${MAX_ROWS} rows; narrow the period for the rest`
          : 'Report downloaded',
      )
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      setRunning(null)
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Reports"
        description={`CSV exports built from the admin API (up to ${MAX_ROWS} rows each).`}
      />
      <div className="flex flex-wrap items-end gap-3">
        <div className="space-y-1.5">
          <Label htmlFor="rep-since">From</Label>
          <Input
            id="rep-since"
            type="date"
            value={since}
            onChange={(e) => setSince(e.target.value)}
            className="w-44"
          />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="rep-until">To</Label>
          <Input
            id="rep-until"
            type="date"
            value={until}
            onChange={(e) => setUntil(e.target.value)}
            className="w-44"
          />
        </div>
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        {reports
          .filter((r) => hasPermission(user, r.permission))
          .map((report) => (
            <Card key={report.key}>
              <CardHeader>
                <CardTitle className="text-base">{report.title}</CardTitle>
                <CardDescription>{report.description}</CardDescription>
              </CardHeader>
              <CardContent>
                <Button
                  variant="outline"
                  disabled={running !== null}
                  onClick={() => void run(report)}
                >
                  {running === report.key ? <Spinner /> : <Download />} Export CSV
                </Button>
              </CardContent>
            </Card>
          ))}
      </div>
    </div>
  )
}
