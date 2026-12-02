import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const toast = vi.hoisted(() =>
  Object.assign(vi.fn(), { success: vi.fn(), error: vi.fn(), info: vi.fn(), message: vi.fn() }),
)
vi.mock('sonner', () => ({ toast, Toaster: () => null }))
const csv = vi.hoisted(() => ({ downloadCsv: vi.fn() }))
vi.mock('@/utils/csv', () => csv)

import AdminSubscriptionsPage from '@/features/admin/subscriptions/AdminSubscriptionsPage'
import type { AdminSubscriptionsQuery } from '@/graphql/generated/graphql'

import { callsTo, GqlError, PENDING, renderWithGraphQL } from '../apollo'
import { signInAs } from '../utils'

type Row = AdminSubscriptionsQuery['adminSubscriptions']['items'][number]

const sub = (id: string, email: string, extra: Partial<Row> = {}): Row => ({
  id,
  userId: `user-${id}`,
  status: 'ACTIVE',
  provider: 'RAZORPAY',
  price: '499.00',
  currency: 'INR',
  currentPeriodEnd: '2026-04-01T00:00:00Z',
  autoRenew: true,
  cancelAtPeriodEnd: false,
  endReason: null,
  createdAt: '2026-03-01T00:00:00Z',
  plan: { code: 'monthly', name: 'Pro Monthly' },
  user: { id: `user-${id}`, email },
  ...extra,
})

const page = (items: Row[], total = items.length): AdminSubscriptionsQuery => ({
  adminSubscriptions: { total, items },
})

describe('admin subscriptions page', () => {
  beforeEach(() => {
    toast.success.mockReset()
    toast.error.mockReset()
    csv.downloadCsv.mockReset()
    signInAs({ role: 'admin', permissions: ['subscriptions:read', 'subscriptions:write'] })
  })

  it('shows a skeleton while loading', () => {
    renderWithGraphQL(<AdminSubscriptionsPage />, {
      handlers: { AdminSubscriptions: () => PENDING },
    })
    expect(screen.getByRole('heading', { name: 'User subscriptions' })).toBeInTheDocument()
    expect(screen.getByLabelText('Loading')).toBeInTheDocument()
  })

  it('shows the error with a retry', async () => {
    let fail = true
    renderWithGraphQL(<AdminSubscriptionsPage />, {
      handlers: {
        AdminSubscriptions: () =>
          fail ? new GqlError('Unavailable') : page([sub('s1', 'ada@x.io')]),
      },
    })
    expect(await screen.findByRole('alert')).toHaveTextContent('Unavailable')
    fail = false
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('ada@x.io')).toBeInTheDocument()
  })

  it('shows an empty state', async () => {
    renderWithGraphQL(<AdminSubscriptionsPage />, { handlers: { AdminSubscriptions: page([]) } })
    expect(await screen.findByText('Nothing here yet')).toBeInTheDocument()
  })

  it('lists active subscriptions by default with renewal details', async () => {
    const { calls } = renderWithGraphQL(<AdminSubscriptionsPage />, {
      handlers: {
        AdminSubscriptions: page([
          sub('s1', 'ada@x.io'),
          sub('s2', 'bob@x.io', { cancelAtPeriodEnd: true, autoRenew: false }),
          sub('s3', 'cy@x.io', {
            status: 'EXPIRED',
            price: null,
            provider: null,
            currentPeriodEnd: null,
            plan: { code: 'free', name: 'Free' },
          }),
        ]),
      },
    })
    expect(await screen.findByText('ada@x.io')).toBeInTheDocument()
    expect(screen.getByText('Auto-renew')).toBeInTheDocument()
    expect(screen.getByText('Cancels at end')).toBeInTheDocument()
    expect(screen.getAllByText('Free').length).toBeGreaterThan(0)
    expect(screen.getByText('Expired')).toBeInTheDocument()
    // Actions only for active subscriptions that have a paid period.
    expect(screen.getAllByRole('button', { name: 'Extend subscription' })).toHaveLength(2)
    expect(callsTo(calls, 'AdminSubscriptions')[0]).toEqual({
      filter: { status: 'ACTIVE', provider: null, planCode: null, paidOnly: false },
      offset: 0,
      limit: 20,
    })
  })

  it('filters by plan code, paid only and status', async () => {
    const { calls } = renderWithGraphQL(<AdminSubscriptionsPage />, {
      handlers: { AdminSubscriptions: page([sub('s1', 'ada@x.io')]) },
    })
    await screen.findByText('ada@x.io')
    await userEvent.type(screen.getByRole('textbox', { name: 'Plan code' }), 'yearly')
    await userEvent.click(screen.getByRole('checkbox', { name: 'Paid only' }))
    await userEvent.click(screen.getByRole('combobox', { name: 'Status' }))
    await userEvent.click(await screen.findByRole('option', { name: 'All statuses' }))
    await waitFor(() =>
      expect(callsTo(calls, 'AdminSubscriptions').at(-1)).toEqual({
        filter: { status: null, provider: null, planCode: 'yearly', paidOnly: true },
        offset: 0,
        limit: 20,
      }),
    )
  })

  it('hides actions without subscriptions:write', async () => {
    signInAs({ role: 'support', permissions: ['subscriptions:read'] })
    renderWithGraphQL(<AdminSubscriptionsPage />, {
      handlers: { AdminSubscriptions: page([sub('s1', 'ada@x.io')]) },
    })
    await screen.findByText('ada@x.io')
    expect(screen.queryByRole('button', { name: 'Extend subscription' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Cancel subscription' })).not.toBeInTheDocument()
  })

  it('extends a subscription after a reason is given', async () => {
    const extend = vi.fn(() => ({
      adminExtendSubscription: { id: 's1', currentPeriodEnd: '2026-04-15T00:00:00Z' },
    }))
    renderWithGraphQL(<AdminSubscriptionsPage />, {
      handlers: {
        AdminSubscriptions: page([sub('s1', 'ada@x.io')]),
        AdminExtendSubscription: extend,
      },
    })
    await userEvent.click(await screen.findByRole('button', { name: 'Extend subscription' }))
    const dialog = await screen.findByRole('dialog', { name: 'Extend ada@x.io' })
    const submit = within(dialog).getByRole('button', { name: 'Extend' })
    expect(submit).toBeDisabled()
    await userEvent.type(within(dialog).getByLabelText('Reason (kept in the audit log)'), 'Outage')
    const days = within(dialog).getByLabelText('Days')
    await userEvent.clear(days)
    await userEvent.type(days, '400')
    expect(submit).toBeDisabled()
    await userEvent.clear(days)
    await userEvent.type(days, '14')
    expect(submit).toBeEnabled()
    await userEvent.click(submit)
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('Subscription extended'))
    expect(extend).toHaveBeenCalledWith({ userId: 'user-s1', days: 14, reason: 'Outage' })
  })

  it('cancels a subscription immediately and reports errors', async () => {
    const cancel = vi
      .fn<() => unknown>()
      .mockReturnValueOnce(new GqlError('Mandate is active'))
      .mockReturnValue({ adminCancelSubscription: { id: 's1', status: 'CANCELLED' } })
    renderWithGraphQL(<AdminSubscriptionsPage />, {
      handlers: {
        AdminSubscriptions: page([sub('s1', 'ada@x.io')]),
        AdminCancelSubscription: cancel,
      },
    })
    await userEvent.click(await screen.findByRole('button', { name: 'Cancel subscription' }))
    const dialog = await screen.findByRole('dialog', { name: 'Cancel ada@x.io' })
    await userEvent.type(
      within(dialog).getByLabelText('Reason (kept in the audit log)'),
      '  Fraud  ',
    )
    await userEvent.click(within(dialog).getByRole('checkbox', { name: /End access now/ }))
    await userEvent.click(within(dialog).getByRole('button', { name: 'Cancel subscription' }))
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith('Mandate is active'))
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    await userEvent.click(within(dialog).getByRole('button', { name: 'Cancel subscription' }))
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('Subscription cancelled'))
    expect(cancel).toHaveBeenLastCalledWith({ userId: 'user-s1', reason: 'Fraud', immediately: true })
  })

  it('exports the loaded subscriptions as CSV', async () => {
    renderWithGraphQL(<AdminSubscriptionsPage />, {
      handlers: { AdminSubscriptions: page([sub('s1', 'ada@x.io')]) },
    })
    await screen.findByText('ada@x.io')
    await userEvent.click(screen.getByRole('button', { name: /Export CSV/ }))
    expect(csv.downloadCsv).toHaveBeenCalledWith(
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
      [
        [
          'ada@x.io',
          'monthly',
          'ACTIVE',
          '499.00',
          'INR',
          '2026-04-01T00:00:00Z',
          true,
          'RAZORPAY',
          '2026-03-01T00:00:00Z',
        ],
      ],
    )
  })
})
