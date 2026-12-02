import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const csv = vi.hoisted(() => ({ downloadCsv: vi.fn() }))
vi.mock('@/utils/csv', () => csv)

import RefundsPage from '@/features/admin/refunds/RefundsPage'
import type { RefundsQuery } from '@/graphql/generated/graphql'

import { callsTo, GqlError, PENDING, renderWithGraphQL } from '../apollo'
import { signInAs } from '../utils'

type Row = RefundsQuery['refunds']['items'][number]

const refund = (id: string, extra: Partial<Row> = {}): Row => ({
  id,
  paymentId: 'p1',
  provider: 'RAZORPAY',
  amount: '100.00',
  currency: 'INR',
  reason: 'Duplicate charge',
  status: 'PROCESSED',
  failureReason: null,
  processedAt: '2026-03-02T10:00:00Z',
  createdAt: '2026-03-01T10:00:00Z',
  ...extra,
})

const page = (items: Row[], total = items.length): RefundsQuery => ({ refunds: { total, items } })

describe('admin refunds page', () => {
  beforeEach(() => {
    csv.downloadCsv.mockReset()
    signInAs({ role: 'admin', permissions: ['payments:read'] })
  })

  it('shows a skeleton while loading', () => {
    renderWithGraphQL(<RefundsPage />, { handlers: { Refunds: () => PENDING } })
    expect(screen.getByRole('heading', { name: 'Refunds' })).toBeInTheDocument()
    expect(screen.getByLabelText('Loading')).toBeInTheDocument()
  })

  it('shows the error with a retry', async () => {
    let fail = true
    renderWithGraphQL(<RefundsPage />, {
      handlers: { Refunds: () => (fail ? new GqlError('Boom') : page([refund('r1')])) },
    })
    expect(await screen.findByRole('alert')).toHaveTextContent('Boom')
    fail = false
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('Duplicate charge')).toBeInTheDocument()
  })

  it('shows an empty state', async () => {
    renderWithGraphQL(<RefundsPage />, { handlers: { Refunds: page([]) } })
    expect(await screen.findByText('Nothing here yet')).toBeInTheDocument()
  })

  it('lists refunds with failures and pages through them', async () => {
    const { calls } = renderWithGraphQL(<RefundsPage />, {
      handlers: {
        Refunds: (v) =>
          v.offset === 0
            ? page(
                [
                  refund('r1'),
                  refund('r2', {
                    status: 'FAILED',
                    failureReason: 'Insufficient balance',
                    reason: null,
                    provider: 'STRIPE',
                    processedAt: null,
                  }),
                ],
                25,
              )
            : page([refund('r3', { reason: 'Second page' })], 25),
      },
    })
    expect(await screen.findByText('Duplicate charge')).toBeInTheDocument()
    expect(screen.getByText('Insufficient balance')).toBeInTheDocument()
    expect(screen.getByText('Failed')).toBeInTheDocument()
    expect(screen.getByText('Processed')).toBeInTheDocument()
    expect(screen.getByText('Stripe')).toBeInTheDocument()
    expect(callsTo(calls, 'Refunds')[0]).toEqual({ offset: 0, limit: 20 })
    await userEvent.click(screen.getByRole('button', { name: 'Next page' }))
    expect(await screen.findByText('Second page')).toBeInTheDocument()
    expect(callsTo(calls, 'Refunds').at(-1)).toEqual({ offset: 20, limit: 20 })
  })

  it('exports the loaded refunds as CSV', async () => {
    renderWithGraphQL(<RefundsPage />, { handlers: { Refunds: page([refund('r1')]) } })
    await screen.findByText('Duplicate charge')
    await userEvent.click(screen.getByRole('button', { name: /Export CSV/ }))
    expect(csv.downloadCsv).toHaveBeenCalledWith(
      'refunds.csv',
      ['requested', 'payment_id', 'amount', 'currency', 'gateway', 'status', 'reason', 'processed'],
      [
        [
          '2026-03-01T10:00:00Z',
          'p1',
          '100.00',
          'INR',
          'RAZORPAY',
          'PROCESSED',
          'Duplicate charge',
          '2026-03-02T10:00:00Z',
        ],
      ],
    )
  })
})
