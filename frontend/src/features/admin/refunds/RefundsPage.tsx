import { useQuery } from '@apollo/client/react'
import { useState } from 'react'

import { DataTable, type TableColumn } from '@/components/common/DataTable'
import { PageHeader } from '@/components/common/PageHeader'
import { StatusBadge } from '@/components/common/StatusBadge'
import { PAGE_SIZE } from '@/config/constants'
import type { RefundsQuery as Result } from '@/graphql/generated/graphql'
import { RefundsQuery } from '@/graphql/queries/admin'
import { downloadCsv } from '@/utils/csv'
import { formatDateTime, formatMoney, humanize } from '@/utils/format'

type Row = Result['refunds']['items'][number]

const columns: TableColumn<Row>[] = [
  {
    id: 'date',
    header: 'Requested',
    accessorFn: (r) => r.createdAt,
    cell: ({ row }) => formatDateTime(row.original.createdAt),
  },
  {
    id: 'amount',
    header: 'Amount',
    accessorFn: (r) => Number(r.amount),
    cell: ({ row }) => formatMoney(row.original.amount, row.original.currency),
  },
  {
    id: 'gateway',
    header: 'Gateway',
    accessorFn: (r) => r.provider,
    cell: ({ row }) => humanize(row.original.provider),
  },
  {
    id: 'reason',
    header: 'Reason',
    accessorFn: (r) => r.reason ?? '',
    cell: ({ row }) => row.original.reason ?? '—',
  },
  {
    id: 'status',
    header: 'Status',
    accessorFn: (r) => r.status,
    cell: ({ row }) => (
      <div>
        <StatusBadge status={row.original.status} />
        {row.original.failureReason ? (
          <p className="text-xs text-destructive">{row.original.failureReason}</p>
        ) : null}
      </div>
    ),
  },
  {
    id: 'processed',
    header: 'Processed',
    accessorFn: (r) => r.processedAt ?? '',
    cell: ({ row }) => formatDateTime(row.original.processedAt),
  },
]

export default function RefundsPage() {
  const [offset, setOffset] = useState(0)
  const { data, loading, error, refetch } = useQuery(RefundsQuery, {
    variables: { offset, limit: PAGE_SIZE },
  })
  const items = data?.refunds.items ?? []
  return (
    <div>
      <PageHeader
        title="Refunds"
        description="Refunds are started from Payments; each issues a credit note."
      />
      <DataTable
        columns={columns}
        data={items}
        loading={loading}
        error={error}
        onRetry={() => void refetch()}
        getRowId={(r) => r.id}
        onExport={() =>
          downloadCsv(
            'refunds.csv',
            [
              'requested',
              'payment_id',
              'amount',
              'currency',
              'gateway',
              'status',
              'reason',
              'processed',
            ],
            items.map((r) => [
              r.createdAt,
              r.paymentId,
              r.amount,
              r.currency,
              r.provider,
              r.status,
              r.reason,
              r.processedAt,
            ]),
          )
        }
        pagination={{
          offset,
          limit: PAGE_SIZE,
          total: data?.refunds.total ?? 0,
          onChange: setOffset,
        }}
      />
    </div>
  )
}
