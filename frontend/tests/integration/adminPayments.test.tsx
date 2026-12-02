import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const toast = vi.hoisted(() =>
  Object.assign(vi.fn(), { success: vi.fn(), error: vi.fn(), info: vi.fn(), message: vi.fn() }),
)
vi.mock('sonner', () => ({ toast, Toaster: () => null }))
const csv = vi.hoisted(() => ({ downloadCsv: vi.fn() }))
vi.mock('@/utils/csv', () => csv)

import AdminPaymentsPage from '@/features/admin/payments/AdminPaymentsPage'
import type { AdminPaymentsQuery, RefundsQuery } from '@/graphql/generated/graphql'

import { callsTo, GqlError, PENDING, renderWithGraphQL } from '../apollo'
import { signInAs } from '../utils'

type Row = AdminPaymentsQuery['adminPayments']['items'][number]

const payment = (id: string, extra: Partial<Row> = {}): Row => ({
  id,
  userId: 'u1',
  provider: 'RAZORPAY',
  purpose: 'SUBSCRIPTION',
  amount: '590.00',
  amountRefunded: '0.00',
  currency: 'INR',
  status: 'SUCCESS',
  method: 'upi',
  paidAt: '2026-03-01T10:00:00Z',
  createdAt: '2026-03-01T10:00:00Z',
  user: { id: 'u1', email: 'ada@x.io' },
  ...extra,
})

const page = (items: Row[], total = items.length): AdminPaymentsQuery => ({
  adminPayments: { total, items },
})
const refunds: RefundsQuery = { refunds: { total: 0, items: [] } }

describe('admin payments page', () => {
  beforeEach(() => {
    toast.success.mockReset()
    toast.error.mockReset()
    csv.downloadCsv.mockReset()
    signInAs({ role: 'admin', permissions: ['payments:read', 'payments:refund'] })
  })

  it('shows a skeleton while loading', () => {
    renderWithGraphQL(<AdminPaymentsPage />, { handlers: { AdminPayments: () => PENDING } })
    expect(screen.getByRole('heading', { name: 'Payments' })).toBeInTheDocument()
    expect(screen.getByLabelText('Loading')).toBeInTheDocument()
  })

  it('shows the error with a retry', async () => {
    let fail = true
    renderWithGraphQL(<AdminPaymentsPage />, {
      handlers: {
        AdminPayments: () => (fail ? new GqlError('Server down') : page([payment('p1')])),
      },
    })
    expect(await screen.findByRole('alert')).toHaveTextContent('Server down')
    fail = false
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('ada@x.io')).toBeInTheDocument()
  })

  it('shows an empty state and disables export', async () => {
    renderWithGraphQL(<AdminPaymentsPage />, { handlers: { AdminPayments: page([]) } })
    expect(await screen.findByText('Nothing here yet')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Export CSV/ })).toBeDisabled()
  })

  it('lists payments with refunds, gateway and status', async () => {
    const { calls } = renderWithGraphQL(<AdminPaymentsPage />, {
      handlers: {
        AdminPayments: page([
          payment('p1', { status: 'PARTIALLY_REFUNDED', amountRefunded: '100.00' }),
          payment('p2', {
            status: 'FAILED',
            provider: 'STRIPE',
            method: null,
            user: null,
            userId: 'u-raw',
          }),
        ]),
      },
    })
    expect(await screen.findByText('ada@x.io')).toBeInTheDocument()
    expect(screen.getByText('u-raw')).toBeInTheDocument()
    expect(screen.getByText(/100\.00 refunded/)).toBeInTheDocument()
    expect(screen.getByText('Razorpay · upi')).toBeInTheDocument()
    expect(screen.getByText('Stripe')).toBeInTheDocument()
    expect(screen.getByText('Partially refunded')).toBeInTheDocument()
    expect(screen.getByText('Failed')).toBeInTheDocument()
    // Only the refundable payment offers a refund.
    expect(screen.getAllByRole('button', { name: 'Refund payment' })).toHaveLength(1)
    expect(callsTo(calls, 'AdminPayments')[0]).toEqual({
      status: null,
      provider: null,
      since: null,
      until: null,
      offset: 0,
      limit: 20,
    })
  })

  it('filters by status on the server', async () => {
    const { calls } = renderWithGraphQL(<AdminPaymentsPage />, {
      handlers: { AdminPayments: page([payment('p1')]) },
    })
    await screen.findByText('ada@x.io')
    await userEvent.click(screen.getByRole('combobox', { name: 'Status' }))
    await userEvent.click(await screen.findByRole('option', { name: 'Refunded' }))
    await waitFor(() =>
      expect(callsTo(calls, 'AdminPayments').at(-1)).toMatchObject({ status: 'REFUNDED' }),
    )
  })

  it('exports the loaded payments as CSV', async () => {
    renderWithGraphQL(<AdminPaymentsPage />, { handlers: { AdminPayments: page([payment('p1')]) } })
    await screen.findByText('ada@x.io')
    await userEvent.click(screen.getByRole('button', { name: /Export CSV/ }))
    expect(csv.downloadCsv).toHaveBeenCalledWith(
      'payments.csv',
      [
        'date',
        'user',
        'amount',
        'refunded',
        'currency',
        'purpose',
        'gateway',
        'method',
        'status',
      ],
      [
        [
          '2026-03-01T10:00:00Z',
          'ada@x.io',
          '590.00',
          '0.00',
          'INR',
          'SUBSCRIPTION',
          'RAZORPAY',
          'upi',
          'SUCCESS',
        ],
      ],
    )
  })

  it('hides refunds without payments:refund', async () => {
    signInAs({ role: 'support', permissions: ['payments:read'] })
    renderWithGraphQL(<AdminPaymentsPage />, { handlers: { AdminPayments: page([payment('p1')]) } })
    await screen.findByText('ada@x.io')
    expect(screen.queryByRole('button', { name: 'Refund payment' })).not.toBeInTheDocument()
  })

  it('validates and requests a partial refund', async () => {
    const refund = vi.fn(() => ({
      refundPayment: { id: 'r1', status: 'PENDING' as const, amount: '50.00' },
    }))
    renderWithGraphQL(<AdminPaymentsPage />, {
      handlers: {
        AdminPayments: page([payment('p1', { amountRefunded: '90.00' })]),
        Refunds: refunds,
        RefundPayment: refund,
      },
    })
    await userEvent.click(await screen.findByRole('button', { name: 'Refund payment' }))
    const dialog = await screen.findByRole('dialog', { name: 'Refund payment' })
    expect(dialog).toHaveTextContent('ada@x.io')
    const amount = within(dialog).getByLabelText('Amount (INR)')
    const submit = within(dialog).getByRole('button', { name: 'Refund' })
    expect(submit).toBeEnabled()
    await userEvent.type(amount, '501')
    expect(submit).toBeDisabled()
    expect(amount).toHaveAttribute('aria-invalid', 'true')
    await userEvent.clear(amount)
    await userEvent.type(amount, '50.00')
    await userEvent.type(within(dialog).getByLabelText('Reason'), 'Duplicate')
    expect(submit).toBeEnabled()
    await userEvent.click(submit)
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('Refund requested'))
    expect(refund).toHaveBeenCalledWith({
      paymentId: 'p1',
      input: { amount: '50.00', reason: 'Duplicate' },
      idempotencyKey: expect.any(String),
    })
  })

  it('requests a full refund when the amount is left empty and reports errors', async () => {
    const refund = vi.fn(() => new GqlError('Gateway rejected the refund'))
    renderWithGraphQL(<AdminPaymentsPage />, {
      handlers: { AdminPayments: page([payment('p1')]), Refunds: refunds, RefundPayment: refund },
    })
    await userEvent.click(await screen.findByRole('button', { name: 'Refund payment' }))
    const dialog = await screen.findByRole('dialog')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Refund' }))
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith('Gateway rejected the refund'))
    expect(refund).toHaveBeenCalledWith({
      paymentId: 'p1',
      input: { amount: null, reason: null },
      idempotencyKey: expect.any(String),
    })
    expect(screen.getByRole('dialog')).toBeInTheDocument()
  })
})
