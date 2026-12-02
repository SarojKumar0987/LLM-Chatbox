import { useMutation, useQuery } from '@apollo/client/react'
import { CalendarPlus, XCircle } from 'lucide-react'
import { useMemo, useState } from 'react'

import { Can } from '@/components/common/Can'
import { DataTable, type TableColumn } from '@/components/common/DataTable'
import { PageHeader } from '@/components/common/PageHeader'
import { StatusBadge } from '@/components/common/StatusBadge'
import { Button } from '@/components/ui/Button'
import { Checkbox } from '@/components/ui/Checkbox'
import { Input } from '@/components/ui/Input'
import { Label } from '@/components/ui/Label'
import { PAGE_SIZE, PERMISSIONS } from '@/config/constants'
import { Field, FilterSelect, FormDialog } from '@/features/admin/components/AdminControls'
import { runAction } from '@/features/admin/utils/adminActions'
import type {
  AdminSubscriptionsQuery as Result,
  PaymentProvider,
  SubscriptionStatus,
} from '@/graphql/generated/graphql'
import {
  AdminCancelSubscriptionMutation,
  AdminExtendSubscriptionMutation,
} from '@/graphql/mutations/admin'
import { AdminSubscriptionsQuery } from '@/graphql/queries/admin'
import { downloadCsv } from '@/utils/csv'
import { formatDate, formatMoney, humanize } from '@/utils/format'

type Row = Result['adminSubscriptions']['items'][number]

function ReasonInput({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  return (
    <Field label="Reason (kept in the audit log)" htmlFor="sub-reason" hint="3–500 characters">
      <Input
        id="sub-reason"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        maxLength={500}
      />
    </Field>
  )
}

function SubscriptionActions({ row }: { row: Row }) {
  const refetchQueries = [AdminSubscriptionsQuery]
  const [cancel] = useMutation(AdminCancelSubscriptionMutation, { refetchQueries })
  const [extend] = useMutation(AdminExtendSubscriptionMutation, { refetchQueries })
  const [reason, setReason] = useState('')
  const [days, setDays] = useState('7')
  const [immediately, setImmediately] = useState(false)
  const reasonOk = reason.trim().length >= 3
  return (
    <div className="flex justify-end gap-1">
      <FormDialog
        trigger={
          <Button variant="ghost" size="icon" aria-label="Extend subscription">
            <CalendarPlus />
          </Button>
        }
        title={`Extend ${row.user?.email ?? 'subscription'}`}
        description="Adds days to the current paid period. Not available while a gateway mandate renews it."
        submitLabel="Extend"
        submitDisabled={!reasonOk || !(Number(days) >= 1 && Number(days) <= 366)}
        onSubmit={() =>
          runAction(
            () =>
              extend({
                variables: { userId: row.userId, days: Number(days), reason: reason.trim() },
              }),
            'Subscription extended',
          )
        }
      >
        <Field label="Days" htmlFor="sub-days">
          <Input
            id="sub-days"
            type="number"
            min={1}
            max={366}
            value={days}
            onChange={(e) => setDays(e.target.value)}
          />
        </Field>
        <ReasonInput value={reason} onChange={setReason} />
      </FormDialog>
      <FormDialog
        trigger={
          <Button variant="ghost" size="icon" aria-label="Cancel subscription">
            <XCircle />
          </Button>
        }
        title={`Cancel ${row.user?.email ?? 'subscription'}`}
        description="The user is notified. Past subscriptions and payments are kept."
        submitLabel="Cancel subscription"
        submitDisabled={!reasonOk}
        onSubmit={() =>
          runAction(
            () => cancel({ variables: { userId: row.userId, reason: reason.trim(), immediately } }),
            'Subscription cancelled',
          )
        }
      >
        <ReasonInput value={reason} onChange={setReason} />
        <Label className="font-normal">
          <Checkbox checked={immediately} onCheckedChange={(v) => setImmediately(v === true)} /> End
          access now (otherwise at the period end)
        </Label>
      </FormDialog>
    </div>
  )
}

const STATUSES: (SubscriptionStatus | 'all')[] = [
  'all',
  'ACTIVE',
  'PAST_DUE',
  'PENDING',
  'CANCELLED',
  'EXPIRED',
]

export default function AdminSubscriptionsPage() {
  const [status, setStatus] = useState<SubscriptionStatus | 'all'>('ACTIVE')
  const [provider, setProvider] = useState<PaymentProvider | 'all'>('all')
  const [planCode, setPlanCode] = useState('')
  const [paidOnly, setPaidOnly] = useState(false)
  const [offset, setOffset] = useState(0)
  const { data, loading, error, refetch } = useQuery(AdminSubscriptionsQuery, {
    variables: {
      filter: {
        status: status === 'all' ? null : status,
        provider: provider === 'all' ? null : provider,
        planCode: planCode.trim() || null,
        paidOnly,
      },
      offset,
      limit: PAGE_SIZE,
    },
  })
  const items = data?.adminSubscriptions.items ?? []

  const columns = useMemo<TableColumn<Row>[]>(
    () => [
      {
        id: 'user',
        header: 'User',
        accessorFn: (s) => s.user?.email ?? '',
        cell: ({ row }) => row.original.user?.email ?? row.original.userId,
      },
      { id: 'plan', header: 'Plan', accessorFn: (s) => s.plan.name },
      {
        id: 'status',
        header: 'Status',
        accessorFn: (s) => s.status,
        cell: ({ row }) => <StatusBadge status={row.original.status} />,
      },
      {
        id: 'price',
        header: 'Price',
        accessorFn: (s) => Number(s.price ?? 0),
        cell: ({ row }) =>
          row.original.price
            ? formatMoney(row.original.price, row.original.currency ?? 'INR')
            : 'Free',
      },
      {
        id: 'end',
        header: 'Period end',
        accessorFn: (s) => s.currentPeriodEnd ?? '',
        cell: ({ row }) => (
          <div>
            {formatDate(row.original.currentPeriodEnd)}
            {row.original.cancelAtPeriodEnd ? (
              <p className="text-xs text-muted-foreground">Cancels at end</p>
            ) : null}
            {row.original.autoRenew &&
            !row.original.cancelAtPeriodEnd &&
            row.original.currentPeriodEnd ? (
              <p className="text-xs text-muted-foreground">Auto-renew</p>
            ) : null}
          </div>
        ),
      },
      {
        id: 'gateway',
        header: 'Gateway',
        accessorFn: (s) => s.provider ?? '',
        cell: ({ row }) => humanize(row.original.provider),
      },
      {
        id: 'actions',
        header: '',
        enableSorting: false,
        cell: ({ row }) =>
          (row.original.status === 'ACTIVE' || row.original.status === 'PAST_DUE') &&
          row.original.currentPeriodEnd ? (
            <Can permission={PERMISSIONS.subscriptionsWrite}>
              <SubscriptionActions row={row.original} />
            </Can>
          ) : null,
      },
    ],
    [],
  )

  return (
    <div>
      <PageHeader title="User subscriptions" description="All subscriptions, including history." />
      <DataTable
        columns={columns}
        data={items}
        loading={loading}
        error={error}
        onRetry={() => void refetch()}
        getRowId={(s) => s.id}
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
              className="w-36"
              placeholder="Plan code"
              aria-label="Plan code"
              value={planCode}
              onChange={(e) => {
                setPlanCode(e.target.value)
                setOffset(0)
              }}
            />
            <Label className="font-normal">
              <Checkbox
                checked={paidOnly}
                onCheckedChange={(v) => {
                  setPaidOnly(v === true)
                  setOffset(0)
                }}
              />{' '}
              Paid only
            </Label>
          </>
        }
        onExport={() =>
          downloadCsv(
            'subscriptions.csv',
            [
              'user',
              'plan',
              'status',
              'price',
              'currency',
              'period_end',
              'auto_renew',
              'gateway',
              'created',
            ],
            items.map((s) => [
              s.user?.email,
              s.plan.code,
              s.status,
              s.price,
              s.currency,
              s.currentPeriodEnd,
              s.autoRenew,
              s.provider,
              s.createdAt,
            ]),
          )
        }
        pagination={{
          offset,
          limit: PAGE_SIZE,
          total: data?.adminSubscriptions.total ?? 0,
          onChange: setOffset,
        }}
      />
    </div>
  )
}
