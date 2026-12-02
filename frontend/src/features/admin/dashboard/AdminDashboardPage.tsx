import { useQuery } from '@apollo/client/react'
import { subDays } from 'date-fns'
import { useMemo, useState } from 'react'

import { BarsChart, ChartCard, DonutChart } from '@/components/common/Charts'
import { ErrorState } from '@/components/common/EmptyState'
import { CardSkeleton } from '@/components/common/Loader'
import { PageHeader, StatCard } from '@/components/common/PageHeader'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/Tabs'
import { AdminDashboardQuery } from '@/graphql/queries/admin'
import { formatCompact, formatDateTime, formatMoney, formatNumber, humanize } from '@/utils/format'

export default function AdminDashboardPage() {
  const [days, setDays] = useState(30)
  const since = useMemo(() => {
    const d = subDays(new Date(), days)
    d.setMinutes(0, 0, 0)
    return d.toISOString()
  }, [days])
  const { data, loading, error, refetch } = useQuery(AdminDashboardQuery, { variables: { since } })
  const d = data?.adminDashboard

  if (error && !d) return <ErrorState error={error} onRetry={() => void refetch()} />
  return (
    <div className="space-y-6">
      <PageHeader
        title="Overview"
        description={d ? `Updated ${formatDateTime(d.generatedAt)}` : undefined}
        actions={
          <Tabs value={String(days)} onValueChange={(v) => setDays(Number(v))}>
            <TabsList>
              <TabsTrigger value="7">7d</TabsTrigger>
              <TabsTrigger value="30">30d</TabsTrigger>
              <TabsTrigger value="90">90d</TabsTrigger>
              <TabsTrigger value="365">1y</TabsTrigger>
            </TabsList>
          </Tabs>
        }
      />
      {!d && loading ? (
        <CardSkeleton count={8} />
      ) : d ? (
        <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <StatCard
              label="Users"
              value={formatNumber(d.users.total)}
              hint={`${formatNumber(d.users.new)} new · ${formatNumber(d.users.activeInPeriod)} active`}
            />
            <StatCard
              label="Verified users"
              value={formatNumber(d.users.verified)}
              hint={`${formatNumber(d.users.active)} enabled accounts`}
            />
            <StatCard
              label="Paid subscriptions"
              value={formatNumber(d.subscriptions.activePaid)}
              hint={`${formatNumber(d.subscriptions.newPaid)} new · ${formatNumber(d.subscriptions.pending)} pending`}
            />
            <StatCard
              label="Net revenue"
              value={
                d.revenue.length
                  ? d.revenue.map((r) => formatMoney(r.net, r.currency)).join(' · ')
                  : '—'
              }
              hint={
                d.revenue
                  .map(
                    (r) =>
                      `${r.payments} payments, ${formatMoney(r.refunded, r.currency)} refunded`,
                  )
                  .join(' · ') || 'No payments'
              }
            />
            <StatCard
              label="Conversations"
              value={formatNumber(d.chat.conversations)}
              hint={`${formatNumber(d.chat.newConversations)} new`}
            />
            <StatCard
              label="Messages"
              value={formatNumber(d.chat.messages)}
              hint={`${formatNumber(d.chat.failedMessages)} failed`}
            />
            <StatCard
              label="LLM tokens"
              value={formatCompact(d.usage.totalTokens)}
              hint={`${formatNumber(d.usage.llmCalls)} calls · ${formatMoney(d.usage.cost, 'USD')}`}
            />
            <StatCard
              label="API requests"
              value={formatNumber(d.api.requests)}
              hint={`${formatNumber(d.api.serverErrors)} server errors · ${d.api.averageDurationMs ?? '—'} ms avg`}
            />
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            <ChartCard title="LLM usage by provider (tokens)">
              <BarsChart
                data={d.providers.map((p) => ({
                  provider: humanize(p.provider),
                  input: p.inputTokens,
                  output: p.outputTokens,
                }))}
                xKey="provider"
                series={[
                  { key: 'input', label: 'Input' },
                  { key: 'output', label: 'Output' },
                ]}
              />
            </ChartCard>
            <ChartCard title="Active subscriptions by plan">
              <DonutChart
                data={d.subscriptions.byPlan.map((p) => ({ name: p.planCode, value: p.count }))}
              />
            </ChartCard>
            <ChartCard title="Revenue by currency">
              <BarsChart
                data={d.revenue.map((r) => ({
                  currency: r.currency,
                  gross: Number(r.gross),
                  refunded: Number(r.refunded),
                  net: Number(r.net),
                }))}
                xKey="currency"
                series={[
                  { key: 'gross', label: 'Gross' },
                  { key: 'refunded', label: 'Refunded' },
                  { key: 'net', label: 'Net' },
                ]}
              />
            </ChartCard>
            <ChartCard title="LLM cost by provider (USD)">
              <DonutChart
                data={d.providers.map((p) => ({
                  name: humanize(p.provider),
                  value: Number(p.cost),
                }))}
              />
            </ChartCard>
          </div>
          <p className="text-xs text-muted-foreground">
            Document statistics aren’t part of the dashboard API yet.
          </p>
        </>
      ) : null}
    </div>
  )
}
