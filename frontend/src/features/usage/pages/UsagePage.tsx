import { useQuery } from '@apollo/client/react'
import { useMemo, useState } from 'react'

import { BarsChart, ChartCard, TrendChart } from '@/components/common/Charts'
import { ErrorState } from '@/components/common/EmptyState'
import { CardSkeleton } from '@/components/common/Loader'
import { PageHeader } from '@/components/common/PageHeader'
import { Progress } from '@/components/ui/Progress'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/Tabs'
import { UsageQuery } from '@/graphql/queries'
import { formatDate, formatDateTime, formatMoney, formatNumber } from '@/utils/format'

function Meter({
  label,
  used,
  limit,
  format = formatNumber,
}: {
  label: string
  used: number
  limit: number | null | undefined
  format?: (v: number) => string
}) {
  const percent = limit ? Math.min(100, Math.round((used / limit) * 100)) : 0
  return (
    <div className="rounded-xl border bg-card p-4">
      <div className="flex items-baseline justify-between text-sm">
        <span className="text-muted-foreground">{label}</span>
        <span className="tabular-nums">
          {format(used)} {limit ? `/ ${format(limit)}` : '(no limit)'}
        </span>
      </div>
      {limit ? (
        <Progress value={percent} className="mt-3 h-2" aria-label={`${label}: ${percent}% used`} />
      ) : null}
    </div>
  )
}

export default function UsagePage() {
  const [days, setDays] = useState(30)
  const { data, loading, error, refetch } = useQuery(UsageQuery, { variables: { days } })
  const history = useMemo(
    () =>
      (data?.usageHistory ?? []).map((d) => ({
        day: formatDate(d.usageDate, 'd MMM'),
        messages: d.messageCount,
        input: d.inputTokens,
        output: d.outputTokens,
      })),
    [data],
  )

  if (error) return <ErrorState error={error} onRetry={() => void refetch()} />
  const u = data?.usage
  return (
    <div className="space-y-6">
      <PageHeader
        title="Usage"
        description={
          u
            ? `${u.planName} plan · daily limits reset ${formatDateTime(u.resetsAt)} (${u.timezone})`
            : undefined
        }
      />
      {!u && loading ? (
        <CardSkeleton count={4} />
      ) : u ? (
        <div className="grid gap-3 md:grid-cols-2">
          <Meter label="Messages today" used={u.messagesToday} limit={u.dailyMessageLimit} />
          <Meter label="Tokens today" used={u.tokensToday} limit={u.dailyTokenLimit} />
          <Meter label="Tokens this period" used={u.tokensThisPeriod} limit={u.monthlyTokenLimit} />
          <Meter
            label="Model cost this period"
            used={Number(u.costThisPeriod)}
            limit={u.monthlyCostLimit ? Number(u.monthlyCostLimit) : null}
            format={(v) => formatMoney(v, 'USD')}
          />
        </div>
      ) : null}
      <Tabs value={String(days)} onValueChange={(v) => setDays(Number(v))}>
        <TabsList>
          <TabsTrigger value="7">7 days</TabsTrigger>
          <TabsTrigger value="30">30 days</TabsTrigger>
          <TabsTrigger value="90">90 days</TabsTrigger>
        </TabsList>
      </Tabs>
      <div className="grid gap-4 lg:grid-cols-2">
        <ChartCard title="Messages per day">
          <BarsChart data={history} xKey="day" series={[{ key: 'messages', label: 'Messages' }]} />
        </ChartCard>
        <ChartCard title="Tokens per day">
          <TrendChart
            data={history}
            xKey="day"
            stacked
            series={[
              { key: 'input', label: 'Input' },
              { key: 'output', label: 'Output' },
            ]}
          />
        </ChartCard>
      </div>
    </div>
  )
}
