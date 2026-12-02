import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const toast = vi.hoisted(() =>
  Object.assign(vi.fn(), { success: vi.fn(), error: vi.fn(), info: vi.fn(), message: vi.fn() }),
)
vi.mock('sonner', () => ({ toast, Toaster: () => null }))
const csv = vi.hoisted(() => ({ downloadCsv: vi.fn() }))
vi.mock('@/utils/csv', () => csv)
const invoice = vi.hoisted(() => ({ downloadInvoice: vi.fn(() => Promise.resolve()) }))
vi.mock('@/features/invoices/utils/downloadInvoice', () => invoice)

import AdminInvoicesPage from '@/features/admin/payments/AdminInvoicesPage'
import type { AdminInvoicesQuery } from '@/graphql/generated/graphql'

import { callsTo, GqlError, PENDING, renderWithGraphQL } from '../apollo'
import { signInAs } from '../utils'

type Row = AdminInvoicesQuery['adminInvoices']['items'][number]

const row = (id: string, invoiceNumber: string, extra: Partial<Row> = {}): Row => ({
  id,
  kind: 'INVOICE',
  invoiceNumber,
  paymentId: 'p1',
  originalInvoiceId: null,
  amount: '500.00',
  taxAmount: '90.00',
  totalAmount: '590.00',
  currency: 'INR',
  status: 'PAID',
  issuedAt: '2026-03-01T10:00:00Z',
  createdAt: '2026-03-01T10:00:00Z',
  ...extra,
})

const page = (items: Row[], total = items.length): AdminInvoicesQuery => ({
  adminInvoices: { total, items },
})

describe('admin invoices page', () => {
  beforeEach(() => {
    csv.downloadCsv.mockReset()
    invoice.downloadInvoice.mockClear()
    signInAs({ role: 'admin', permissions: ['payments:read'] })
  })

  it('shows a skeleton while loading', () => {
    renderWithGraphQL(<AdminInvoicesPage />, { handlers: { AdminInvoices: () => PENDING } })
    expect(screen.getByRole('heading', { name: 'Invoices' })).toBeInTheDocument()
    expect(screen.getByLabelText('Loading')).toBeInTheDocument()
  })

  it('shows the error with a retry', async () => {
    let fail = true
    renderWithGraphQL(<AdminInvoicesPage />, {
      handlers: {
        AdminInvoices: () => (fail ? new GqlError('Nope') : page([row('i1', 'INV-0001')])),
      },
    })
    expect(await screen.findByRole('alert')).toHaveTextContent('Nope')
    fail = false
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('INV-0001')).toBeInTheDocument()
  })

  it('shows an empty state', async () => {
    renderWithGraphQL(<AdminInvoicesPage />, { handlers: { AdminInvoices: page([]) } })
    expect(await screen.findByText('Nothing here yet')).toBeInTheDocument()
  })

  it('lists invoices and credit notes and downloads a PDF', async () => {
    const { calls } = renderWithGraphQL(<AdminInvoicesPage />, {
      handlers: {
        AdminInvoices: page(
          [
            row('i1', 'INV-0001'),
            row('i2', 'CN-0001', { kind: 'CREDIT_NOTE', status: 'ISSUED', issuedAt: null }),
          ],
          30,
        ),
      },
    })
    expect(await screen.findByText('INV-0001')).toBeInTheDocument()
    expect(screen.getByText('Credit note')).toBeInTheDocument()
    expect(screen.getByText('Paid')).toBeInTheDocument()
    expect(screen.getByText('1–20 of 30')).toBeInTheDocument()
    expect(callsTo(calls, 'AdminInvoices')[0]).toEqual({
      filter: { kind: null, status: null, invoiceNumber: null },
      offset: 0,
      limit: 20,
    })
    await userEvent.click(screen.getByRole('button', { name: 'Download CN-0001' }))
    expect(invoice.downloadInvoice).toHaveBeenCalledWith('i2', 'CN-0001')
  })

  it('filters by invoice number and type on the server', async () => {
    const { calls } = renderWithGraphQL(<AdminInvoicesPage />, {
      handlers: { AdminInvoices: page([row('i1', 'INV-0001')]) },
    })
    await screen.findByText('INV-0001')
    await userEvent.type(screen.getByRole('textbox', { name: 'Invoice number' }), 'INV-9')
    await waitFor(() =>
      expect(callsTo(calls, 'AdminInvoices').at(-1)).toMatchObject({
        filter: { invoiceNumber: 'INV-9' },
      }),
    )
    await userEvent.click(screen.getByRole('combobox', { name: 'Type' }))
    await userEvent.click(await screen.findByRole('option', { name: 'Credit notes' }))
    await waitFor(() =>
      expect(callsTo(calls, 'AdminInvoices').at(-1)).toMatchObject({
        filter: { kind: 'CREDIT_NOTE', invoiceNumber: 'INV-9' },
      }),
    )
  })

  it('exports the loaded invoices as CSV', async () => {
    renderWithGraphQL(<AdminInvoicesPage />, {
      handlers: { AdminInvoices: page([row('i1', 'INV-0001')]) },
    })
    await screen.findByText('INV-0001')
    await userEvent.click(screen.getByRole('button', { name: /Export CSV/ }))
    expect(csv.downloadCsv).toHaveBeenCalledWith(
      'invoices.csv',
      ['number', 'type', 'issued', 'amount', 'tax', 'total', 'currency', 'status'],
      [['INV-0001', 'INVOICE', '2026-03-01T10:00:00Z', '500.00', '90.00', '590.00', 'INR', 'PAID']],
    )
  })
})
