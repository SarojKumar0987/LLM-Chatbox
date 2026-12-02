import { useMutation, useQuery } from '@apollo/client/react'
import { Check } from 'lucide-react'
import { useMemo, useState } from 'react'
import { toast } from 'sonner'

import { ConfirmDialog } from '@/components/common/ConfirmDialog'
import { ErrorState } from '@/components/common/EmptyState'
import { CardSkeleton } from '@/components/common/Loader'
import { PageHeader } from '@/components/common/PageHeader'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { CheckoutDialog } from '@/features/payments/components/CheckoutDialog'
import type { PlanFieldsFragment } from '@/graphql/generated/graphql'
import { ChangePlanMutation } from '@/graphql/mutations'
import { EntitlementsQuery, PlansQuery, SubscriptionOverviewQuery } from '@/graphql/queries'
import { errorMessage } from '@/utils/errors'
import { formatMoney, humanize, limitText } from '@/utils/format'

function isFree(plan: PlanFieldsFragment): boolean {
  return Number(plan.price) <= 0
}

function featureLines(plan: PlanFieldsFragment): string[] {
  const lines = [
    `${limitText(plan.dailyMessageLimit)} messages a day`,
    `${limitText(plan.monthlyTokenLimit)} tokens a month`,
    plan.providers.length ? `Models: ${plan.providers.map(humanize).join(', ')}` : null,
  ]
  const features =
    plan.features && typeof plan.features === 'object'
      ? (plan.features as Record<string, unknown>)
      : {}
  for (const [key, value] of Object.entries(features)) {
    if (value === false || value === 'false' || value === '0') continue
    lines.push(
      value === true || value === 'true' ? humanize(key) : `${humanize(key)}: ${String(value)}`,
    )
  }
  return lines.filter((l): l is string => Boolean(l))
}

export default function PricingPage() {
  const [interval, setInterval] = useState<'MONTH' | 'YEAR'>('MONTH')
  const plans = useQuery(PlansQuery)
  const overview = useQuery(SubscriptionOverviewQuery)
  const [changePlan] = useMutation(ChangePlanMutation, {
    refetchQueries: [SubscriptionOverviewQuery, EntitlementsQuery],
  })
  const current = overview.data?.currentSubscription
  const currentPrice = Number(current?.price ?? 0)

  const visible = useMemo(
    () =>
      [...(plans.data?.plans ?? [])]
        .filter((p) => isFree(p) || p.billingInterval === interval)
        .sort((a, b) => a.sortOrder - b.sortOrder || Number(a.price) - Number(b.price)),
    [plans.data, interval],
  )

  if (plans.error) return <ErrorState error={plans.error} onRetry={() => void plans.refetch()} />

  return (
    <div>
      <PageHeader
        title="Plans"
        description="Prices include GST. Paid plans unlock more messages, models and document chat."
      />
      <Tabs
        value={interval}
        onValueChange={(v) => setInterval(v as 'MONTH' | 'YEAR')}
        className="mb-6"
      >
        <TabsList>
          <TabsTrigger value="MONTH">Monthly</TabsTrigger>
          <TabsTrigger value="YEAR">Yearly</TabsTrigger>
        </TabsList>
      </Tabs>
      {plans.loading && !plans.data ? (
        <CardSkeleton count={3} />
      ) : (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {visible.map((plan) => {
            const isCurrent = current?.plan.id === plan.id
            const downgrade = !isFree(plan) ? Number(plan.price) < currentPrice : currentPrice > 0
            return (
              <Card key={plan.id} className={isCurrent ? 'border-primary' : undefined}>
                <CardHeader>
                  <div className="flex items-center justify-between">
                    <CardTitle>{plan.name}</CardTitle>
                    {isCurrent ? <Badge>Current</Badge> : null}
                  </div>
                  {plan.description ? <CardDescription>{plan.description}</CardDescription> : null}
                  <p className="pt-2 text-3xl font-semibold">
                    {isFree(plan) ? 'Free' : formatMoney(plan.price, plan.currency)}
                    {!isFree(plan) ? (
                      <span className="text-sm font-normal text-muted-foreground">
                        /{plan.billingInterval === 'YEAR' ? 'year' : 'month'}
                      </span>
                    ) : null}
                  </p>
                </CardHeader>
                <CardContent>
                  <ul className="space-y-2 text-sm">
                    {featureLines(plan).map((line) => (
                      <li key={line} className="flex gap-2">
                        <Check className="mt-0.5 size-4 shrink-0 text-success" /> {line}
                      </li>
                    ))}
                  </ul>
                </CardContent>
                <CardFooter>
                  {isCurrent ? (
                    <Button variant="outline" className="w-full" disabled>
                      Your plan
                    </Button>
                  ) : downgrade ? (
                    <ConfirmDialog
                      trigger={
                        <Button variant="outline" className="w-full">
                          Switch to {plan.name}
                        </Button>
                      }
                      title={`Switch to ${plan.name}?`}
                      description="The change takes effect at the end of your current billing period; you keep your current plan until then."
                      confirmLabel="Schedule change"
                      onConfirm={() =>
                        changePlan({ variables: { planId: plan.id } }).then(
                          () => toast.success(`${plan.name} starts when your current period ends`),
                          (e: unknown) => toast.error(errorMessage(e)),
                        )
                      }
                    />
                  ) : (
                    <CheckoutDialog
                      planId={plan.id}
                      title={`Upgrade to ${plan.name}`}
                      description={`${formatMoney(plan.price, plan.currency)} per ${plan.billingInterval === 'YEAR' ? 'year' : 'month'}, GST included. Your plan changes as soon as the payment is confirmed.`}
                      trigger={<Button className="w-full">Upgrade</Button>}
                    />
                  )}
                </CardFooter>
              </Card>
            )
          })}
        </div>
      )}
    </div>
  )
}
