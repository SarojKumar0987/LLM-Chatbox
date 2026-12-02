import { useQuery } from '@apollo/client/react'
import { useState } from 'react'

import { DataTable } from '@/components/common/DataTable'
import { PageHeader } from '@/components/common/PageHeader'
import { Input } from '@/components/ui/Input'
import { PAGE_SIZE } from '@/config/constants'
import { FilterSelect } from '@/features/admin/components/AdminControls'
import { invoiceColumns } from '@/features/invoices/components/invoiceColumns'
import type { InvoiceKind, InvoiceStatus } from '@/graphql/generated/graphql'
import { AdminInvoicesQuery } from '@/graphql/queries/admin'
import { useDebounce } from '@/hooks/useDebounce'
import { downloadCsv } from '@/utils/csv'

export default function AdminInvoicesPage() {
  const [kind, setKind] = useState<InvoiceKind | 'all'>('all')
  const [status, setStatus] = useState<InvoiceStatus | 'all'>('all')
  const [number, setNumber] = useState('')
  const [offset, setOffset] = useState(0)
  const invoiceNumber = useDebounce(number.trim())
  const { data, loading, error, refetch } = useQuery(AdminInvoicesQuery, {
    variables: {
      filter: {
        kind: kind === 'all' ? null : kind,
        status: status === 'all' ? null : status,
        invoiceNumber: invoiceNumber || null,
      },
      offset,
      limit: PAGE_SIZE,
    },
  })
  const items = data?.adminInvoices.items ?? []
  return (
    <div>
      <PageHeader title="Invoices" description="Invoices and credit notes of all users." />
      <DataTable
        columns={invoiceColumns}
        data={items}
        loading={loading}
        error={error}
        onRetry={() => void refetch()}
        getRowId={(i) => i.id}
        toolbar={
          <>
            <Input
              className="w-48"
              placeholder="Invoice number"
              aria-label="Invoice number"
              value={number}
              onChange={(e) => {
                setNumber(e.target.value)
                setOffset(0)
              }}
            />
            <FilterSelect
              label="Type"
              value={kind}
              onChange={(v) => {
                setKind(v)
                setOffset(0)
              }}
              options={[
                { value: 'all', label: 'All types' },
                { value: 'INVOICE', label: 'Invoices' },
                { value: 'CREDIT_NOTE', label: 'Credit notes' },
              ]}
            />
            <FilterSelect
              label="Status"
              value={status}
              onChange={(v) => {
                setStatus(v)
                setOffset(0)
              }}
              options={[
                { value: 'all', label: 'All statuses' },
                { value: 'ISSUED', label: 'Issued' },
                { value: 'PAID', label: 'Paid' },
                { value: 'VOID', label: 'Void' },
                { value: 'DRAFT', label: 'Draft' },
              ]}
            />
          </>
        }
        onExport={() =>
          downloadCsv(
            'invoices.csv',
            ['number', 'type', 'issued', 'amount', 'tax', 'total', 'currency', 'status'],
            items.map((i) => [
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
        }
        pagination={{
          offset,
          limit: PAGE_SIZE,
          total: data?.adminInvoices.total ?? 0,
          onChange: setOffset,
        }}
      />
    </div>
  )
}
