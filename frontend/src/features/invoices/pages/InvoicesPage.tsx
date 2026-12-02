import { useQuery } from '@apollo/client/react'
import { useState } from 'react'

import { DataTable } from '@/components/common/DataTable'
import { PageHeader } from '@/components/common/PageHeader'
import { PAGE_SIZE } from '@/config/constants'
import { BillingProfileForm } from '@/features/invoices/components/BillingProfileForm'
import { invoiceColumns } from '@/features/invoices/components/invoiceColumns'
import { InvoicesQuery } from '@/graphql/queries'

export default function InvoicesPage() {
  const [offset, setOffset] = useState(0)
  const { data, loading, error, refetch } = useQuery(InvoicesQuery, {
    variables: { offset, limit: PAGE_SIZE },
  })
  return (
    <div className="space-y-8">
      <div>
        <PageHeader title="Invoices" description="Invoices and credit notes for your payments." />
        <DataTable
          columns={invoiceColumns}
          data={data?.invoices.items ?? []}
          loading={loading}
          error={error}
          onRetry={() => void refetch()}
          getRowId={(i) => i.id}
          emptyTitle="No invoices yet"
          pagination={{
            offset,
            limit: PAGE_SIZE,
            total: data?.invoices.total ?? 0,
            onChange: setOffset,
          }}
        />
      </div>
      <BillingProfileForm />
    </div>
  )
}
