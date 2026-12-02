import { useQuery } from '@apollo/client/react'
import { useState } from 'react'

import { BarsChart, ChartCard } from '@/components/common/Charts'
import { DataTable, type TableColumn } from '@/components/common/DataTable'
import { ErrorState } from '@/components/common/EmptyState'
import { CardSkeleton } from '@/components/common/Loader'
import { PageHeader, StatCard } from '@/components/common/PageHeader'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/Tabs'
import type { UsageStatsQuery as UsageStats } from '@/graphql/generated/graphql'
import { UsageStatsQuery } from '@/graphql/queries/admin'
import { downloadCsv } from '@/utils/csv'
import { formatCompact, formatMoney, formatNumber } from '@/utils/format'

type TopUser = UsageStats['usageStats']['topUsers'][number]

const topUserColumns: TableColumn<TopUser>[] = [
  { id: 'email', header: 'User', accessorFn: (u) => u.email },
  {
    id: 'messages',
    header: 'Messages',
    accessorFn: (u) => u.messages,
    cell: ({ row }) => formatNumber(row.original.messages),
  },
  {
    id: 'tokens',
    header: 'Tokens',
    accessorFn: (u) => u.tokens,
    cell: ({ row }) => formatNumber(row.original.tokens),
  },
  {
    id: 'cost',
    header: 'Cost',
    accessorFn: (u) => Number(u.cost),
    cell: ({ row }) => formatMoney(row.original.cost, 'USD'),
  },
]

export default function AnalyticsPage() {
  const [days, setDays] = useState(30)
  const { data, loading, error, refetch } = useQuery(UsageStatsQuery, {
    variables: { days, top: 20 },
  })
  const s = data?.usageStats
  if (error && !s) return <ErrorState error={error} onRetry={() => void refetch()} />
  return (
    <div className="space-y-6">
      <PageHeader
        title="Token usage analytics"
        actions={
          <Tabs value={String(days)} onValueChange={(v) => setDays(Number(v))}>
            <TabsList>
              <TabsTrigger value="7">7d</TabsTrigger>
              <TabsTrigger value="30">30d</TabsTrigger>
              <TabsTrigger value="90">90d</TabsTrigger>
            </TabsList>
          </Tabs>
        }
      />
      {!s && loading ? (
        <CardSkeleton />
      ) : s ? (
        <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <StatCard label="Active users" value={formatNumber(s.activeUsers)} />
            <StatCard label="Messages" value={formatNumber(s.messages)} />
            <StatCard
              label="Tokens"
              value={formatCompact(s.inputTokens + s.outputTokens)}
              hint={`${formatCompact(s.inputTokens)} in · ${formatCompact(s.outputTokens)} out`}
            />
            <StatCard
              label="LLM cost"
              value={formatMoney(s.cost, 'USD')}
              hint={
                s.averageCostPerMessage
                  ? `${formatMoney(s.averageCostPerMessage, 'USD')} per message`
                  : undefined
              }
            />
          </div>
          <ChartCard title="Tokens by model">
            <BarsChart
              data={s.byModel.map((m) => ({
                model: m.model,
                input: m.inputTokens,
                output: m.outputTokens,
              }))}
              xKey="model"
              series={[
                { key: 'input', label: 'Input' },
                { key: 'output', label: 'Output' },
              ]}
            />
          </ChartCard>
          <section>
            <h2 className="mb-3 text-lg font-semibold">Top users</h2>
            <DataTable
              columns={topUserColumns}
              data={s.topUsers}
              getRowId={(u) => u.userId}
              onExport={() =>
                downloadCsv(
                  `top-users-${days}d.csv`,
                  ['email', 'messages', 'tokens', 'cost_usd'],
                  s.topUsers.map((u) => [u.email, u.messages, u.tokens, u.cost]),
                )
              }
            />
          </section>
        </>
      ) : null}
    </div>
  )
}
