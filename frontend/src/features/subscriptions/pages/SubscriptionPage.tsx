import { useMutation, useQuery } from '@apollo/client/react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { toast } from 'sonner'

import { ConfirmDialog } from '@/components/common/ConfirmDialog'
import { DataTable, type TableColumn } from '@/components/common/DataTable'
import { ErrorState } from '@/components/common/EmptyState'
import { CardSkeleton } from '@/components/common/Loader'
import { PageHeader, StatCard } from '@/components/common/PageHeader'
import { StatusBadge } from '@/components/common/StatusBadge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Label } from '@/components/ui/label'
import { Switch } from '@/components/ui/switch'
import { PAGE_SIZE, ROUTES } from '@/config/constants'
import { CheckoutDialog } from '@/features/payments/components/CheckoutDialog'
import type { SubscriptionFieldsFragment } from '@/graphql/generated/graphql'
import {
  CancelPendingSubscriptionMutation,
  CancelSubscriptionMutation,
  ResumeSubscriptionMutation,
  SetAutoRenewMutation,
} from '@/graphql/mutations'
import {
  EntitlementsQuery,
  SubscriptionHistoryQuery,
  SubscriptionOverviewQuery,
} from '@/graphql/queries'
import { errorMessage } from '@/utils/errors'
import { formatDate, formatMoney, humanize, limitText } from '@/utils/format'

const historyColumns: TableColumn<SubscriptionFieldsFragment>[] = [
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
      row.original.price ? formatMoney(row.original.price, row.original.currency ?? 'INR') : 'Free',
  },
  {
    id: 'start',
    header: 'Started',
    accessorFn: (s) => s.currentPeriodStart ?? '',
    cell: ({ row }) => formatDate(row.original.currentPeriodStart),
  },
  {
    id: 'end',
    header: 'Ended / ends',
    accessorFn: (s) => s.endedAt ?? s.currentPeriodEnd ?? '',
    cell: ({ row }) => formatDate(row.original.endedAt ?? row.original.currentPeriodEnd),
  },
  {
    id: 'reason',
    header: 'Reason',
    enableSorting: false,
    cell: ({ row }) => humanize(row.original.endReason),
  },
]

export default function SubscriptionPage() {
  const [offset, setOffset] = useState(0)
  const overview = useQuery(SubscriptionOverviewQuery)
  const entitlements = useQuery(EntitlementsQuery)
  const history = useQuery(SubscriptionHistoryQuery, { variables: { offset, limit: PAGE_SIZE } })
  const refetchQueries = [SubscriptionOverviewQuery, SubscriptionHistoryQuery, EntitlementsQuery]
  const [cancel] = useMutation(CancelSubscriptionMutation, { refetchQueries })
  const [cancelPending] = useMutation(CancelPendingSubscriptionMutation, { refetchQueries })
  const [resume] = useMutation(ResumeSubscriptionMutation, { refetchQueries })
  const [setAutoRenew, autoRenewState] = useMutation(SetAutoRenewMutation, { refetchQueries })
  const [immediately, setImmediately] = useState(false)

  const run = (action: Promise<unknown>, success: string) =>
    action.then(
      () => toast.success(success),
      (e: unknown) => toast.error(errorMessage(e)),
    )

  if (overview.error)
    return <ErrorState error={overview.error} onRetry={() => void overview.refetch()} />
  const sub = overview.data?.currentSubscription
  const pending = overview.data?.pendingSubscription
  const plan = entitlements.data?.entitlements
  const paid = Boolean(sub && !sub.isUnlimited && sub.currentPeriodEnd)

  return (
    <div className="space-y-8">
      <PageHeader
        title="Subscription"
        actions={
          <Button asChild variant="outline">
            <Link to={ROUTES.pricing}>Compare plans</Link>
          </Button>
        }
      />
      {!sub ? (
        <CardSkeleton count={3} />
      ) : (
        <Card>
          <CardHeader className="flex-row items-center justify-between">
            <CardTitle className="flex items-center gap-2">
              {sub.plan.name} <StatusBadge status={sub.status} />
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-3">
              <StatCard
                label="Price"
                value={sub.price ? formatMoney(sub.price, sub.currency ?? 'INR') : 'Free'}
                hint={
                  sub.billingInterval
                    ? `per ${sub.billingInterval === 'YEAR' ? 'year' : 'month'}`
                    : undefined
                }
              />
              <StatCard
                label={sub.cancelAtPeriodEnd ? 'Access ends' : 'Renews / expires'}
                value={sub.isUnlimited ? 'Never' : formatDate(sub.currentPeriodEnd)}
                hint={
                  sub.remainingDays !== null && sub.remainingDays !== undefined
                    ? `${sub.remainingDays} days left`
                    : undefined
                }
              />
              <StatCard
                label="Messages left today"
                value={limitText(plan?.remaining.messagesLeftToday)}
                hint={`Tokens this period: ${limitText(plan?.remaining.tokensLeftThisPeriod)}`}
              />
            </div>
            {sub.cancelAtPeriodEnd ? (
              <p className="rounded-md bg-warning/10 px-3 py-2 text-sm">
                Your plan is cancelled and ends on {formatDate(sub.currentPeriodEnd)}. You’ll move
                to Free after that.
              </p>
            ) : null}
            {sub.scheduledPlanId ? (
              <p className="rounded-md bg-accent px-3 py-2 text-sm">
                A plan change is scheduled for {formatDate(sub.currentPeriodEnd)}.
              </p>
            ) : null}
            {paid ? (
              <div className="flex flex-wrap items-center gap-3">
                <div className="flex items-center gap-2">
                  <Switch
                    id="auto-renew-current"
                    checked={sub.autoRenew}
                    disabled={autoRenewState.loading || sub.cancelAtPeriodEnd}
                    onCheckedChange={(value) =>
                      void run(
                        setAutoRenew({ variables: { autoRenew: value } }),
                        value ? 'Auto-renew on' : 'Auto-renew off',
                      )
                    }
                  />
                  <Label htmlFor="auto-renew-current">Auto-renew</Label>
                </div>
                <CheckoutDialog
                  title="Renew your plan"
                  description="The new period starts when the current one ends."
                  trigger={<Button variant="outline">Renew now</Button>}
                />
                {sub.cancelAtPeriodEnd || sub.scheduledPlanId ? (
                  <Button
                    variant="outline"
                    onClick={() => void run(resume(), 'Subscription resumed')}
                  >
                    Keep my plan
                  </Button>
                ) : (
                  <ConfirmDialog
                    trigger={<Button variant="destructive">Cancel subscription</Button>}
                    title="Cancel your subscription?"
                    description="By default you keep access until the end of the paid period. Refunds follow the refund policy."
                    confirmLabel="Cancel subscription"
                    destructive
                    onConfirm={() =>
                      run(
                        cancel({ variables: { immediately } }),
                        immediately ? 'Moved to Free' : 'Cancelled at the end of the period',
                      )
                    }
                  >
                    <label className="flex items-center gap-2 text-sm">
                      <input
                        type="checkbox"
                        checked={immediately}
                        onChange={(e) => setImmediately(e.target.checked)}
                      />
                      End access now instead
                    </label>
                  </ConfirmDialog>
                )}
              </div>
            ) : (
              <Button asChild>
                <Link to={ROUTES.pricing}>Upgrade</Link>
              </Button>
            )}
          </CardContent>
        </Card>
      )}
      {pending ? (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Waiting for payment: {pending.plan.name}</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-wrap gap-2">
            <Button asChild variant="outline">
              <Link to={ROUTES.payments}>View payments</Link>
            </Button>
            <Button
              variant="ghost"
              onClick={() => void run(cancelPending(), 'Pending change cancelled')}
            >
              Cancel this change
            </Button>
          </CardContent>
        </Card>
      ) : null}
      <section>
        <h2 className="mb-3 text-lg font-semibold">History</h2>
        <DataTable
          columns={historyColumns}
          data={history.data?.subscriptions.items ?? []}
          loading={history.loading}
          error={history.error}
          getRowId={(s) => s.id}
          pagination={{
            offset,
            limit: PAGE_SIZE,
            total: history.data?.subscriptions.total ?? 0,
            onChange: setOffset,
          }}
        />
      </section>
    </div>
  )
}
