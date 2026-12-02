import { Download } from 'lucide-react'

import type { TableColumn } from '@/components/common/DataTable'
import { StatusBadge } from '@/components/common/StatusBadge'
import { Button } from '@/components/ui/button'
import { downloadInvoice } from '@/features/invoices/utils/downloadInvoice'
import type { InvoiceFieldsFragment } from '@/graphql/generated/graphql'
import { formatDate, formatMoney, humanize } from '@/utils/format'

export const invoiceColumns: TableColumn<InvoiceFieldsFragment>[] = [
  { id: 'number', header: 'Number', accessorFn: (i) => i.invoiceNumber },
  {
    id: 'kind',
    header: 'Type',
    accessorFn: (i) => i.kind,
    cell: ({ row }) => humanize(row.original.kind),
  },
  {
    id: 'date',
    header: 'Issued',
    accessorFn: (i) => i.issuedAt ?? i.createdAt,
    cell: ({ row }) => formatDate(row.original.issuedAt ?? row.original.createdAt),
  },
  {
    id: 'total',
    header: 'Total',
    accessorFn: (i) => Number(i.totalAmount),
    cell: ({ row }) => (
      <div>
        {formatMoney(row.original.totalAmount, row.original.currency)}
        <p className="text-xs text-muted-foreground">
          GST {formatMoney(row.original.taxAmount, row.original.currency)}
        </p>
      </div>
    ),
  },
  {
    id: 'status',
    header: 'Status',
    accessorFn: (i) => i.status,
    cell: ({ row }) => <StatusBadge status={row.original.status} />,
  },
  {
    id: 'download',
    header: '',
    enableSorting: false,
    cell: ({ row }) => (
      <Button
        variant="ghost"
        size="icon"
        aria-label={`Download ${row.original.invoiceNumber}`}
        onClick={() => void downloadInvoice(row.original.id, row.original.invoiceNumber)}
      >
        <Download />
      </Button>
    ),
  },
]
