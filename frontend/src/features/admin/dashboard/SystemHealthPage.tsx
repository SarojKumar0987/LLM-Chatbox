import { useMutation, useQuery } from '@apollo/client/react'
import { RefreshCw } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'

import { ConfirmDialog } from '@/components/common/ConfirmDialog'
import { PageHeader, StatCard } from '@/components/common/PageHeader'
import { StatusBadge } from '@/components/common/StatusBadge'
import { Button } from '@/components/ui/Button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/Card'
import { env } from '@/config/env'
import { FilterSelect } from '@/features/admin/components/AdminControls'
import { runAction } from '@/features/admin/utils/adminActions'
import type { CacheNamespace } from '@/graphql/generated/graphql'
import { ClearCacheMutation } from '@/graphql/mutations/admin'
import { CacheStatsQuery } from '@/graphql/queries/admin'
import { formatNumber } from '@/utils/format'

interface Readiness {
  status: string
  checks: Record<string, string>
  redis_latency_ms: number | null
}

async function fetchReadiness(): Promise<{ ready: Readiness | null; error: string | null }> {
  try {
    const response = await fetch(`${env.apiUrl}/health/ready`)
    return { ready: (await response.json()) as Readiness, error: null }
  } catch {
    return { ready: null, error: 'The API is unreachable' }
  }
}

const NAMESPACES: CacheNamespace[] = [
  'PLANS',
  'MODELS',
  'PERMISSIONS',
  'SUBSCRIPTIONS',
  'DASHBOARD',
  'ALL',
]

export default function SystemHealthPage() {
  const [ready, setReady] = useState<Readiness | null>(null)
  const [readyError, setReadyError] = useState<string | null>(null)
  const cache = useQuery(CacheStatsQuery, { pollInterval: 30_000 })
  const [clearCache] = useMutation(ClearCacheMutation, { refetchQueries: [CacheStatsQuery] })
  const [namespace, setNamespace] = useState<CacheNamespace>('DASHBOARD')

  const [nonce, setNonce] = useState(0)

  useEffect(() => {
    let cancelled = false
    const load = () =>
      fetchReadiness().then((result) => {
        if (cancelled) return
        setReady(result.ready)
        setReadyError(result.error)
      })
    void load()
    const timer = setInterval(() => void load(), 30_000)
    return () => {
      cancelled = true
      clearInterval(timer)
    }
  }, [nonce])
  const check = useCallback(() => setNonce((n) => n + 1), [])

  const c = cache.data?.cacheStats
  return (
    <div className="space-y-6">
      <PageHeader
        title="System health"
        actions={
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              check()
              void cache.refetch()
            }}
          >
            <RefreshCw /> Refresh
          </Button>
        }
      />
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Services</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-3 sm:grid-cols-3">
          <StatCard
            label="API"
            value={
              readyError ? (
                <StatusBadge status="FAILED" />
              ) : (
                <StatusBadge status={ready?.status === 'ok' ? 'ACTIVE' : 'PENDING'} />
              )
            }
            hint={readyError ?? ready?.status}
          />
          {Object.entries(ready?.checks ?? {}).map(([name, result]) => (
            <StatCard
              key={name}
              label={name === 'database' ? 'PostgreSQL' : 'Redis'}
              value={<StatusBadge status={result === 'ok' ? 'ACTIVE' : 'FAILED'} />}
              hint={result}
            />
          ))}
        </CardContent>
      </Card>
      {c ? (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Cache</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <StatCard
                label="Redis"
                value={<StatusBadge status={c.redisOk ? 'ACTIVE' : 'FAILED'} />}
                hint={
                  c.error ??
                  (c.latencyMs !== null && c.latencyMs !== undefined
                    ? `${c.latencyMs} ms`
                    : undefined)
                }
              />
              <StatCard
                label="Hit rate (this process)"
                value={
                  c.hitRate !== null && c.hitRate !== undefined
                    ? `${Math.round(c.hitRate * 100)}%`
                    : '—'
                }
                hint={`${formatNumber(c.processHits)} hits · ${formatNumber(c.processMisses)} misses`}
              />
              <StatCard
                label="Memory"
                value={c.usedMemory ?? '—'}
                hint={`${formatNumber(c.connectedClients)} clients`}
              />
              <StatCard
                label="Cached keys"
                value={formatNumber(c.keys.reduce((n, k) => n + k.keys, 0))}
                hint={c.keys.map((k) => `${k.group}: ${k.keys}`).join(' · ')}
              />
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <FilterSelect
                label="Cache namespace"
                value={namespace}
                onChange={setNamespace}
                options={NAMESPACES.map((n) => ({
                  value: n,
                  label: n.charAt(0) + n.slice(1).toLowerCase(),
                }))}
              />
              <ConfirmDialog
                trigger={<Button variant="outline">Clear cache</Button>}
                title={`Clear the ${namespace.toLowerCase()} cache?`}
                description="Entries are reloaded from the database on next use. Rate limits and usage counters are never cleared."
                confirmLabel="Clear"
                onConfirm={() =>
                  runAction(async () => {
                    const r = await clearCache({ variables: { namespace } })
                    return r.data?.clearCache
                  }, 'Cache cleared')
                }
              />
            </div>
          </CardContent>
        </Card>
      ) : null}
    </div>
  )
}
