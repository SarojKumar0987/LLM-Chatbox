import { useMutation, useQuery } from '@apollo/client/react'
import { RotateCcw } from 'lucide-react'
import { useMemo, useRef, useState } from 'react'

import { Can } from '@/components/common/Can'
import { DataTable, type TableColumn } from '@/components/common/DataTable'
import { PageHeader } from '@/components/common/PageHeader'
import { StatusBadge } from '@/components/common/StatusBadge'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { PAGE_SIZE, PERMISSIONS } from '@/config/constants'
import { Field, FilterSelect, FormDialog } from '@/features/admin/components/AdminControls'
import { orNull, runAction } from '@/features/admin/utils/adminActions'
import type {
  AdminPaymentsQuery as Result,
  PaymentProvider,
  PaymentStatus,
} from '@/graphql/generated/graphql'
import { RefundPaymentMutation } from '@/graphql/mutations/admin'
import { AdminPaymentsQuery, RefundsQuery } from '@/graphql/queries/admin'
import { downloadCsv } from '@/utils/csv'
import { formatDateTime, formatMoney, humanize } from '@/utils/format'

type Row = Result['adminPayments']['items'][number]

const AMOUNT = /^\d{1,8}(\.\d{1,2})?$/

/** Full (amount empty) or partial refund. One idempotency key per dialog: retrying the
 * same request after a timeout returns the same refund instead of refunding twice. */
function RefundDialog({ payment }: { payment: Row }) {
  const [refund] = useMutation(RefundPaymentMutation, {
    refetchQueries: [AdminPaymentsQuery, RefundsQuery],
  })
  const [amount, setAmount] = useState('')
  const [reason, setReason] = useState('')
  const key = useRef(crypto.randomUUID())
  const refundable = Number(payment.amount) - Number(payment.amountRefunded)
  const amountOk =
    !amount || (AMOUNT.test(amount) && Number(amount) > 0 && Number(amount) <= refundable)
  return (
    <FormDialog
      trigger={
        <Button variant="ghost" size="icon" aria-label="Refund payment">
          <RotateCcw />
        </Button>
      }
      title="Refund payment"
      description={`${formatMoney(payment.amount, payment.currency)} paid by ${payment.user?.email ?? payment.userId}; up to ${formatMoney(refundable, payment.currency)} refundable. The server checks the amount again.`}
      submitLabel="Refund"
      submitDisabled={!amountOk}
      onOpenChange={(open) => {
        if (open) key.current = crypto.randomUUID()
      }}
      onSubmit={() =>
        runAction(
          () =>
            refund({
              variables: {
                paymentId: payment.id,
                input: { amount: orNull(amount), reason: orNull(reason) },
                idempotencyKey: key.current,
              },
            }),
          'Refund requested',
        )
      }
    >
      <Field
        label={`Amount (${payment.currency})`}
        htmlFor="rf-amount"
        hint="Leave empty for a full refund of what's left"
      >
        <Input
          id="rf-amount"
          inputMode="decimal"
          value={amount}
          onChange={(e) => setAmount(e.target.value)}
          aria-invalid={!amountOk}
        />
      </Field>
      <Field label="Reason" htmlFor="rf-reason">
        <Input
          id="rf-reason"
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          maxLength={500}
        />
      </Field>
    </FormDialog>
  )
}

const STATUSES: (PaymentStatus | 'all')[] = [
  'all',
  'SUCCESS',
  'PENDING',
  'PROCESSING',
  'FAILED',
  'CANCELLED',
  'REFUNDED',
  'PARTIALLY_REFUNDED',
]

export default function AdminPaymentsPage() {
  const [status, setStatus] = useState<PaymentStatus | 'all'>('all')
  const [provider, setProvider] = useState<PaymentProvider | 'all'>('all')
  const [since, setSince] = useState('')
  const [until, setUntil] = useState('')
  const [offset, setOffset] = useState(0)
  const { data, loading, error, refetch } = useQuery(AdminPaymentsQuery, {
    variables: {
      status: status === 'all' ? null : status,
      provider: provider === 'all' ? null : provider,
      since: since ? new Date(since).toISOString() : null,
      until: until ? new Date(`${until}T23:59:59`).toISOString() : null,
      offset,
      limit: PAGE_SIZE,
    },
  })
  const items = data?.adminPayments.items ?? []

  const columns = useMemo<TableColumn<Row>[]>(
    () => [
      {
        id: 'date',
        header: 'Date',
        accessorFn: (p) => p.createdAt,
        cell: ({ row }) => formatDateTime(row.original.createdAt),
      },
      {
        id: 'user',
        header: 'User',
        accessorFn: (p) => p.user?.email ?? '',
        cell: ({ row }) => row.original.user?.email ?? row.original.userId,
      },
      {
        id: 'amount',
        header: 'Amount',
        accessorFn: (p) => Number(p.amount),
        cell: ({ row }) => (
          <div>
            {formatMoney(row.original.amount, row.original.currency)}
            {Number(row.original.amountRefunded) > 0 ? (
              <p className="text-xs text-muted-foreground">
                −{formatMoney(row.original.amountRefunded, row.original.currency)} refunded
              </p>
            ) : null}
          </div>
        ),
      },
      {
        id: 'purpose',
        header: 'Purpose',
        accessorFn: (p) => p.purpose,
        cell: ({ row }) => humanize(row.original.purpose),
      },
      {
        id: 'gateway',
        header: 'Gateway',
        accessorFn: (p) => p.provider,
        cell: ({ row }) =>
          `${humanize(row.original.provider)}${row.original.method ? ` · ${row.original.method}` : ''}`,
      },
      {
        id: 'status',
        header: 'Status',
        accessorFn: (p) => p.status,
        cell: ({ row }) => <StatusBadge status={row.original.status} />,
      },
      {
        id: 'actions',
        header: '',
        enableSorting: false,
        cell: ({ row }) =>
          row.original.status === 'SUCCESS' || row.original.status === 'PARTIALLY_REFUNDED' ? (
            <Can permission={PERMISSIONS.paymentsRefund}>
              <RefundDialog payment={row.original} />
            </Can>
          ) : null,
      },
    ],
    [],
  )

  return (
    <div>
      <PageHeader
        title="Payments"
        description="Amounts include GST and come from the gateways’ verified records."
      />
      <DataTable
        columns={columns}
        data={items}
        loading={loading}
        error={error}
        onRetry={() => void refetch()}
        getRowId={(p) => p.id}
        toolbar={
          <>
            <FilterSelect
              label="Status"
              value={status}
              onChange={(v) => {
                setStatus(v)
                setOffset(0)
              }}
              options={STATUSES.map((s) => ({
                value: s,
                label: s === 'all' ? 'All statuses' : humanize(s),
              }))}
              className="w-44"
            />
            <FilterSelect
              label="Gateway"
              value={provider}
              onChange={(v) => {
                setProvider(v)
                setOffset(0)
              }}
              options={[
                { value: 'all', label: 'All gateways' },
                { value: 'RAZORPAY', label: 'Razorpay' },
                { value: 'STRIPE', label: 'Stripe' },
              ]}
            />
            <Input
              type="date"
              className="w-40"
              aria-label="From date"
              value={since}
              onChange={(e) => {
                setSince(e.target.value)
                setOffset(0)
              }}
            />
            <Input
              type="date"
              className="w-40"
              aria-label="To date"
              value={until}
              onChange={(e) => {
                setUntil(e.target.value)
                setOffset(0)
              }}
            />
          </>
        }
        onExport={() =>
          downloadCsv(
            'payments.csv',
            [
              'date',
              'user',
              'amount',
              'refunded',
              'currency',
              'purpose',
              'gateway',
              'method',
              'status',
            ],
            items.map((p) => [
              p.createdAt,
              p.user?.email,
              p.amount,
              p.amountRefunded,
              p.currency,
              p.purpose,
              p.provider,
              p.method,
              p.status,
            ]),
          )
        }
        pagination={{
          offset,
          limit: PAGE_SIZE,
          total: data?.adminPayments.total ?? 0,
          onChange: setOffset,
        }}
      />
    </div>
  )
}
