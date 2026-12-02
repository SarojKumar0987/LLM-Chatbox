import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const csv = vi.hoisted(() => ({ downloadCsv: vi.fn() }))
vi.mock('@/utils/csv', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/utils/csv')>()),
  downloadCsv: csv.downloadCsv,
}))

import AnalyticsPage from '@/features/admin/analytics/AnalyticsPage'
import type { UsageStatsQuery } from '@/graphql/generated/graphql'

import { callsTo, GqlError, PENDING, renderWithGraphQL } from '../apollo'
import { signInAs } from '../utils'

function stats(extra: Partial<UsageStatsQuery['usageStats']> = {}): UsageStatsQuery {
  return {
    usageStats: {
      since: '2026-11-01T00:00:00Z',
      activeUsers: 1234,
      messages: 5678,
      inputTokens: 1000,
      outputTokens: 500,
      cost: '12.50',
      averageCostPerMessage: '0.02',
      byModel: [
        { model: 'claude', requests: 10, inputTokens: 800, outputTokens: 400, cost: '10.00' },
      ],
      topUsers: [{ userId: 'u1', email: 'top@x.io', messages: 4321, tokens: 98765, cost: '9.99' }],
      ...extra,
    },
  }
}

describe('admin analytics page', () => {
  beforeEach(() => {
    csv.downloadCsv.mockReset()
    signInAs({ role: 'admin', permissions: ['usage:read'] })
  })

  it('shows card skeletons while loading', () => {
    renderWithGraphQL(<AnalyticsPage />, { handlers: { UsageStats: () => PENDING } })
    expect(screen.getByRole('heading', { name: 'Token usage analytics' })).toBeInTheDocument()
    expect(document.querySelector('[aria-busy="true"]')).toBeInTheDocument()
    expect(screen.queryByText('Active users')).not.toBeInTheDocument()
  })

  it('shows the error with a retry that reloads the stats', async () => {
    let fail = true
    renderWithGraphQL(<AnalyticsPage />, {
      handlers: { UsageStats: () => (fail ? new GqlError('Stats unavailable') : stats()) },
    })
    expect(await screen.findByRole('alert')).toHaveTextContent('Stats unavailable')
    fail = false
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('Active users')).toBeInTheDocument()
  })

  it('shows totals, the model chart and top users', async () => {
    const { calls } = renderWithGraphQL(<AnalyticsPage />, { handlers: { UsageStats: stats() } })
    expect(await screen.findByText('Active users')).toBeInTheDocument()
    expect(screen.getByText('1,234')).toBeInTheDocument()
    expect(screen.getByText('5,678')).toBeInTheDocument()
    expect(screen.getByText(/per message/)).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Tokens by model' })).toBeInTheDocument()
    expect(screen.getByText('top@x.io')).toBeInTheDocument()
    expect(screen.getByText('4,321')).toBeInTheDocument()
    expect(callsTo(calls, 'UsageStats')[0]).toEqual({ days: 30, top: 20 })
  })

  it('omits the per-message hint and shows an empty top-users table', async () => {
    renderWithGraphQL(<AnalyticsPage />, {
      handlers: { UsageStats: stats({ averageCostPerMessage: null, topUsers: [] }) },
    })
    expect(await screen.findByText('Active users')).toBeInTheDocument()
    expect(screen.queryByText(/per message/)).not.toBeInTheDocument()
    expect(screen.getByText('Nothing here yet')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Export CSV/ })).toBeDisabled()
  })

  it('switches the period and exports top users', async () => {
    const { calls } = renderWithGraphQL(<AnalyticsPage />, { handlers: { UsageStats: stats() } })
    await screen.findByText('top@x.io')
    await userEvent.click(screen.getByRole('tab', { name: '7d' }))
    await waitFor(() => expect(callsTo(calls, 'UsageStats').at(-1)).toEqual({ days: 7, top: 20 }))
    await screen.findByText('top@x.io')
    await userEvent.click(screen.getByRole('button', { name: /Export CSV/ }))
    expect(csv.downloadCsv).toHaveBeenCalledWith(
      'top-users-7d.csv',
      ['email', 'messages', 'tokens', 'cost_usd'],
      [['top@x.io', 4321, 98765, '9.99']],
    )
  })
})
