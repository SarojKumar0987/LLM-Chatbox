import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const toast = vi.hoisted(() =>
  Object.assign(vi.fn(), { success: vi.fn(), error: vi.fn(), info: vi.fn(), message: vi.fn() }),
)
vi.mock('sonner', () => ({ toast, Toaster: () => null }))

import SubscriptionPage from '@/features/subscriptions/pages/SubscriptionPage'
import type {
  EntitlementsQuery,
  SubscriptionHistoryQuery,
  SubscriptionOverviewQuery,
} from '@/graphql/generated/graphql'

import { callsTo, GqlError, PENDING, renderWithGraphQL, type Handlers } from '../apollo'
import { signInAs } from '../utils'

type Sub = SubscriptionOverviewQuery['currentSubscription']

const freeSub: Sub = {
  id: 'sub-free',
  status: 'ACTIVE',
  provider: null,
  price: null,
  currency: null,
  billingInterval: null,
  currentPeriodStart: '2026-11-01T00:00:00Z',
  currentPeriodEnd: null,
  autoRenew: false,
  cancelAtPeriodEnd: false,
  canceledAt: null,
  endedAt: null,
  endReason: null,
  scheduledPlanId: null,
  renewsSubscriptionId: null,
  isUnlimited: true,
  remainingDays: null,
  createdAt: '2026-11-01T00:00:00Z',
  plan: { id: 'plan-free', code: 'free', name: 'Free', billingInterval: 'MONTH' },
}

const paidSub: Sub = {
  ...freeSub,
  id: 'sub-pro',
  provider: 'RAZORPAY',
  price: '499.00',
  currency: 'INR',
  billingInterval: 'MONTH',
  currentPeriodEnd: '2026-12-14T00:00:00Z',
  isUnlimited: false,
  remainingDays: 12,
  plan: { id: 'plan-pro', code: 'pro', name: 'Pro Monthly', billingInterval: 'MONTH' },
}

const entitlements: EntitlementsQuery = {
  entitlements: {
    planCode: 'pro',
    planName: 'Pro Monthly',
    subscriptionStatus: 'ACTIVE',
    accessEndsAt: null,
    allowedModelIds: [],
    ragEnabled: true,
    documentUploadEnabled: true,
    maxDocuments: 10,
    maxFileSizeMb: 20,
    dailyMessageLimit: 100,
    dailyTokenLimit: null,
    monthlyTokenLimit: 5000000,
    monthlyCostLimit: null,
    remaining: {
      messagesLeftToday: 37,
      tokensLeftToday: null,
      tokensLeftThisPeriod: null,
      costLeftThisPeriod: null,
      requestsPerMinute: 20,
      resetsAt: '2026-12-03T00:00:00Z',
      periodResetsAt: '2026-12-14T00:00:00Z',
    },
  },
}

const emptyHistory: SubscriptionHistoryQuery = {
  subscriptions: { total: 0, hasMore: false, items: [] },
}

function overview(current: Sub, pending: Sub | null = null): SubscriptionOverviewQuery {
  return { currentSubscription: current, pendingSubscription: pending }
}

function handlers(extra: Handlers = {}): Handlers {
  return {
    SubscriptionOverview: overview(paidSub),
    Entitlements: entitlements,
    SubscriptionHistory: emptyHistory,
    ...extra,
  }
}

describe('subscription page', () => {
  beforeEach(() => {
    toast.success.mockReset()
    toast.error.mockReset()
    signInAs({})
  })

  it('shows placeholders while the subscription loads', () => {
    renderWithGraphQL(<SubscriptionPage />, {
      handlers: handlers({ SubscriptionOverview: () => PENDING }),
    })
    expect(screen.getByRole('heading', { name: 'Subscription' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Compare plans' })).toHaveAttribute('href', '/pricing')
    expect(screen.queryByText('Pro Monthly')).not.toBeInTheDocument()
  })

  it('shows the error and retries', async () => {
    let fail = true
    renderWithGraphQL(<SubscriptionPage />, {
      handlers: handlers({
        SubscriptionOverview: () => (fail ? new GqlError('Service unavailable') : overview(paidSub)),
      }),
    })
    expect(await screen.findByRole('alert')).toHaveTextContent('Service unavailable')
    fail = false
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('Pro Monthly')).toBeInTheDocument()
  })

  it('offers an upgrade on the free plan and shows an empty history', async () => {
    renderWithGraphQL(<SubscriptionPage />, {
      handlers: handlers({ SubscriptionOverview: overview(freeSub) }),
    })
    expect(await screen.findByText('Never')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Upgrade' })).toHaveAttribute('href', '/pricing')
    expect(screen.queryByRole('switch', { name: 'Auto-renew' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Cancel subscription' })).not.toBeInTheDocument()
    expect(await screen.findByText('Nothing here yet')).toBeInTheDocument()
  })

  it('shows the paid plan details and remaining limits', async () => {
    renderWithGraphQL(<SubscriptionPage />, { handlers: handlers() })
    expect(await screen.findByText('Pro Monthly')).toBeInTheDocument()
    expect(screen.getByText('per month')).toBeInTheDocument()
    expect(screen.getByText('Renews / expires')).toBeInTheDocument()
    expect(screen.getByText('14 Dec 2026')).toBeInTheDocument()
    expect(screen.getByText('12 days left')).toBeInTheDocument()
    expect(await screen.findByText('37')).toBeInTheDocument()
    expect(screen.getByText('Tokens this period: Unlimited')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Renew now' })).toBeInTheDocument()
  })

  it('turns auto-renew on', async () => {
    const setAutoRenew = vi.fn(() => ({ setAutoRenew: { id: 'sub-pro', autoRenew: true } }))
    const { calls } = renderWithGraphQL(<SubscriptionPage />, {
      handlers: handlers({ SetAutoRenew: setAutoRenew }),
    })
    await userEvent.click(await screen.findByRole('switch', { name: 'Auto-renew' }))
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('Auto-renew on'))
    expect(setAutoRenew).toHaveBeenCalledWith({ autoRenew: true })
    // The overview is reloaded after the change.
    await waitFor(() => expect(callsTo(calls, 'SubscriptionOverview').length).toBeGreaterThan(1))
  })

  it('reports a failed auto-renew change', async () => {
    renderWithGraphQL(<SubscriptionPage />, {
      handlers: handlers({ SetAutoRenew: new GqlError('Mandate setup failed') }),
    })
    await userEvent.click(await screen.findByRole('switch', { name: 'Auto-renew' }))
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith('Mandate setup failed'))
  })

  it('cancels at the end of the period by default', async () => {
    const cancel = vi.fn(() => ({ cancelSubscription: { id: 'sub-pro', status: 'ACTIVE' } }))
    renderWithGraphQL(<SubscriptionPage />, {
      handlers: handlers({ CancelSubscription: cancel }),
    })
    await userEvent.click(await screen.findByRole('button', { name: 'Cancel subscription' }))
    const dialog = await screen.findByRole('alertdialog')
    expect(dialog).toHaveTextContent('Cancel your subscription?')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Cancel subscription' }))
    await waitFor(() =>
      expect(toast.success).toHaveBeenCalledWith('Cancelled at the end of the period'),
    )
    expect(cancel).toHaveBeenCalledWith({ immediately: false })
  })

  it('can end access immediately', async () => {
    const cancel = vi.fn(() => ({ cancelSubscription: { id: 'sub-pro', status: 'CANCELLED' } }))
    renderWithGraphQL(<SubscriptionPage />, {
      handlers: handlers({ CancelSubscription: cancel }),
    })
    await userEvent.click(await screen.findByRole('button', { name: 'Cancel subscription' }))
    const dialog = await screen.findByRole('alertdialog')
    await userEvent.click(within(dialog).getByRole('checkbox', { name: 'End access now instead' }))
    await userEvent.click(within(dialog).getByRole('button', { name: 'Cancel subscription' }))
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('Moved to Free'))
    expect(cancel).toHaveBeenCalledWith({ immediately: true })
  })

  it('lets a cancelled plan be resumed', async () => {
    const resume = vi.fn(() => ({ resumeSubscription: { id: 'sub-pro', status: 'ACTIVE' } }))
    renderWithGraphQL(<SubscriptionPage />, {
      handlers: handlers({
        SubscriptionOverview: overview({ ...paidSub, cancelAtPeriodEnd: true }),
        ResumeSubscription: resume,
      }),
    })
    expect(await screen.findByText(/Your plan is cancelled and ends on 14 Dec 2026/)).toBeInTheDocument()
    expect(screen.getByText('Access ends')).toBeInTheDocument()
    expect(screen.getByRole('switch', { name: 'Auto-renew' })).toBeDisabled()
    expect(screen.queryByRole('button', { name: 'Cancel subscription' })).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Keep my plan' }))
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('Subscription resumed'))
    expect(resume).toHaveBeenCalled()
  })

  it('mentions a scheduled plan change', async () => {
    renderWithGraphQL(<SubscriptionPage />, {
      handlers: handlers({
        SubscriptionOverview: overview({ ...paidSub, scheduledPlanId: 'plan-yearly' }),
      }),
    })
    expect(
      await screen.findByText('A plan change is scheduled for 14 Dec 2026.'),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Keep my plan' })).toBeInTheDocument()
  })

  it('shows a pending change and cancels it', async () => {
    const cancelPending = vi.fn(() => ({
      cancelPendingSubscription: { id: 'sub-next', status: 'CANCELLED' },
    }))
    renderWithGraphQL(<SubscriptionPage />, {
      handlers: handlers({
        SubscriptionOverview: overview(paidSub, {
          ...paidSub,
          id: 'sub-next',
          status: 'PENDING',
          plan: { id: 'plan-y', code: 'yearly', name: 'Pro Yearly', billingInterval: 'YEAR' },
        }),
        CancelPendingSubscription: cancelPending,
      }),
    })
    expect(await screen.findByText('Waiting for payment: Pro Yearly')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'View payments' })).toHaveAttribute(
      'href',
      '/account/payments',
    )
    await userEvent.click(screen.getByRole('button', { name: 'Cancel this change' }))
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('Pending change cancelled'))
    expect(cancelPending).toHaveBeenCalled()
  })

  it('lists past subscriptions with pagination', async () => {
    const { calls } = renderWithGraphQL(<SubscriptionPage />, {
      handlers: handlers({
        SubscriptionHistory: (v) => ({
          subscriptions: {
            total: 21,
            hasMore: v.offset === 0,
            items:
              v.offset === 0
                ? [
                    {
                      ...paidSub,
                      id: 'old-1',
                      status: 'EXPIRED',
                      endedAt: '2026-10-01T00:00:00Z',
                      endReason: 'PERIOD_ENDED',
                      currentPeriodStart: '2026-09-01T00:00:00Z',
                      plan: { ...paidSub.plan, name: 'Starter' },
                    },
                  ]
                : [{ ...freeSub, id: 'old-2', plan: { ...freeSub.plan, name: 'Legacy Free' } }],
          },
        }),
      }),
    })
    expect(await screen.findByText('Starter')).toBeInTheDocument()
    expect(screen.getByText('Expired')).toBeInTheDocument()
    expect(screen.getByText('Period ended')).toBeInTheDocument()
    expect(screen.getByText('1 Oct 2026')).toBeInTheDocument()
    expect(callsTo(calls, 'SubscriptionHistory')[0]).toEqual({ offset: 0, limit: 20 })
    await userEvent.click(screen.getByRole('button', { name: 'Next page' }))
    expect(await screen.findByText('Legacy Free')).toBeInTheDocument()
    expect(callsTo(calls, 'SubscriptionHistory').at(-1)).toEqual({ offset: 20, limit: 20 })
  })
})
