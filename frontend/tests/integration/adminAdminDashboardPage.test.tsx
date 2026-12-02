import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it } from 'vitest'

import AdminDashboardPage from '@/features/admin/dashboard/AdminDashboardPage'
import type { AdminDashboardQuery } from '@/graphql/generated/graphql'

import { callsTo, GqlError, PENDING, renderWithGraphQL } from '../apollo'
import { signInAs } from '../utils'

type Revenue = AdminDashboardQuery['adminDashboard']['revenue']

function dashboard(
  revenue: Revenue = [
    { currency: 'INR', gross: '1000.00', refunded: '100.00', net: '900.00', payments: 7 },
  ],
): AdminDashboardQuery {
  return {
    adminDashboard: {
      since: '2026-11-01T00:00:00Z',
      until: '2026-12-01T00:00:00Z',
      generatedAt: '2026-12-01T10:30:00Z',
      users: { total: 4321, active: 4000, verified: 3900, new: 12, activeInPeriod: 345 },
      subscriptions: {
        activePaid: 77,
        activeFree: 300,
        pending: 2,
        newPaid: 5,
        byPlan: [{ planCode: 'pro', count: 77 }],
      },
      revenue,
      chat: { conversations: 2500, newConversations: 40, messages: 98000, failedMessages: 3 },
      usage: {
        inputTokens: 1000,
        outputTokens: 2000,
        totalTokens: 3000,
        cost: '4.20',
        llmCalls: 650,
      },
      providers: [
        {
          provider: 'anthropic',
          llmCalls: 650,
          inputTokens: 1000,
          outputTokens: 2000,
          cost: '4.20',
        },
      ],
      api: {
        requests: 123456,
        clientErrors: 10,
        serverErrors: 4,
        averageDurationMs: null,
        graphqlRequests: 100000,
      },
    },
  }
}

describe('admin dashboard page', () => {
  beforeEach(() => signInAs({ role: 'admin', permissions: ['dashboard:read'] }))

  it('shows skeletons while loading', () => {
    renderWithGraphQL(<AdminDashboardPage />, { handlers: { AdminDashboard: () => PENDING } })
    expect(screen.getByRole('heading', { name: 'Overview' })).toBeInTheDocument()
    expect(document.querySelector('[aria-busy="true"]')).toBeInTheDocument()
  })

  it('shows the error and retries', async () => {
    let fail = true
    renderWithGraphQL(<AdminDashboardPage />, {
      handlers: { AdminDashboard: () => (fail ? new GqlError('Dashboard down') : dashboard()) },
    })
    expect(await screen.findByRole('alert')).toHaveTextContent('Dashboard down')
    fail = false
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('4,321')).toBeInTheDocument()
  })

  it('shows the key figures and charts', async () => {
    renderWithGraphQL(<AdminDashboardPage />, { handlers: { AdminDashboard: dashboard() } })
    expect(await screen.findByText('4,321')).toBeInTheDocument()
    expect(screen.getByText(/^Updated /)).toBeInTheDocument()
    expect(screen.getByText('12 new · 345 active')).toBeInTheDocument()
    expect(screen.getByText('77')).toBeInTheDocument()
    expect(screen.getByText(/7 payments, .*100.* refunded/)).toBeInTheDocument()
    expect(screen.getByText('98,000')).toBeInTheDocument()
    expect(screen.getByText('3 failed')).toBeInTheDocument()
    expect(screen.getByText('123,456')).toBeInTheDocument()
    expect(screen.getByText('4 server errors · — ms avg')).toBeInTheDocument()
    for (const title of [
      'LLM usage by provider (tokens)',
      'Active subscriptions by plan',
      'Revenue by currency',
      'LLM cost by provider (USD)',
    ]) {
      expect(screen.getByRole('region', { name: title })).toBeInTheDocument()
    }
  })

  it('says when there were no payments', async () => {
    renderWithGraphQL(<AdminDashboardPage />, { handlers: { AdminDashboard: dashboard([]) } })
    expect(await screen.findByText('No payments')).toBeInTheDocument()
  })

  it('reloads for a different period', async () => {
    const { calls } = renderWithGraphQL(<AdminDashboardPage />, {
      handlers: { AdminDashboard: dashboard() },
    })
    await screen.findByText('4,321')
    await userEvent.click(screen.getByRole('tab', { name: '7d' }))
    await waitFor(() => expect(callsTo(calls, 'AdminDashboard')).toHaveLength(2))
    const [first, second] = callsTo(calls, 'AdminDashboard')
    const since30 = Date.parse(String(first?.since))
    const since7 = Date.parse(String(second?.since))
    expect(since7 - since30).toBeGreaterThan(22 * 86_400_000)
    expect(since7).toBeLessThan(Date.now())
  })
})
