import { useMutation, useQuery } from '@apollo/client/react'
import { useMemo, useState } from 'react'
import { toast } from 'sonner'

import { DataTable, type TableColumn } from '@/components/common/DataTable'
import { PageHeader } from '@/components/common/PageHeader'
import { StatusBadge } from '@/components/common/StatusBadge'
import { Button } from '@/components/ui/button'
import { PAGE_SIZE } from '@/config/constants'
import type { PaymentFieldsFragment } from '@/graphql/generated/graphql'
import { CancelPaymentMutation } from '@/graphql/mutations'
import { PaymentsQuery, SubscriptionOverviewQuery } from '@/graphql/queries'
import { errorMessage } from '@/utils/errors'
import { formatDateTime, formatMoney, humanize } from '@/utils/format'

export default function PaymentsPage() {
  const [offset, setOffset] = useState(0)
  const { data, loading, error, refetch } = useQuery(PaymentsQuery, {
    variables: { offset, limit: PAGE_SIZE },
  })
  const [cancel] = useMutation(CancelPaymentMutation, {
    refetchQueries: [PaymentsQuery, SubscriptionOverviewQuery],
  })

  const columns = useMemo<TableColumn<PaymentFieldsFragment>[]>(
    () => [
      {
        id: 'date',
        header: 'Date',
        accessorFn: (p) => p.createdAt,
        cell: ({ row }) => formatDateTime(row.original.createdAt),
      },
      {
        id: 'purpose',
        header: 'For',
        accessorFn: (p) => p.purpose,
        cell: ({ row }) => humanize(row.original.purpose),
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
                Refunded {formatMoney(row.original.amountRefunded, row.original.currency)}
              </p>
            ) : null}
          </div>
        ),
      },
      {
        id: 'provider',
        header: 'Gateway',
        accessorFn: (p) => p.provider,
        cell: ({ row }) => humanize(row.original.provider),
      },
      {
        id: 'status',
        header: 'Status',
        accessorFn: (p) => p.status,
        cell: ({ row }) => (
          <div className="space-y-1">
            <StatusBadge status={row.original.status} />
            {row.original.failureReason ? (
              <p className="max-w-48 text-xs text-destructive">{row.original.failureReason}</p>
            ) : null}
          </div>
        ),
      },
      {
        id: 'actions',
        header: '',
        enableSorting: false,
        cell: ({ row }) =>
          row.original.status === 'PENDING' ? (
            <Button
              variant="ghost"
              size="sm"
              onClick={() =>
                cancel({ variables: { paymentId: row.original.id } }).then(
                  () => toast.success('Payment cancelled'),
                  (e: unknown) => toast.error(errorMessage(e)),
                )
              }
            >
              Cancel
            </Button>
          ) : null,
      },
    ],
    [cancel],
  )

  return (
    <div>
      <PageHeader title="Payments" description="Your payment history. Amounts include GST." />
      <DataTable
        columns={columns}
        data={data?.payments.items ?? []}
        loading={loading}
        error={error}
        onRetry={() => void refetch()}
        getRowId={(p) => p.id}
        emptyTitle="No payments yet"
        pagination={{
          offset,
          limit: PAGE_SIZE,
          total: data?.payments.total ?? 0,
          onChange: setOffset,
        }}
      />
    </div>
  )
}
