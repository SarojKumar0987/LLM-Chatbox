import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const toast = vi.hoisted(() =>
  Object.assign(vi.fn(), { success: vi.fn(), error: vi.fn(), info: vi.fn(), message: vi.fn() }),
)
vi.mock('sonner', () => ({ toast, Toaster: () => null }))

import AdminNotificationsPage from '@/features/admin/notifications/AdminNotificationsPage'
import type { AdminNotificationsQuery } from '@/graphql/generated/graphql'

import { callsTo, GqlError, PENDING, renderWithGraphQL } from '../apollo'
import { signInAs } from '../utils'

type Row = AdminNotificationsQuery['adminNotifications']['items'][number]

const row = (id: string, title: string, extra: Partial<Row> = {}): Row => ({
  id,
  type: 'announcement',
  title,
  body: null,
  readAt: null,
  createdAt: '2026-03-01T10:00:00Z',
  user: { id: 'u1', email: 'ada@x.io' },
  ...extra,
})

const page = (items: Row[], total = items.length): AdminNotificationsQuery => ({
  adminNotifications: { total, items },
})

const USER_ID = '0b9c9a3e-1234-4cde-8f00-1234567890ab'

describe('admin notifications page', () => {
  beforeEach(() => {
    toast.success.mockReset()
    toast.error.mockReset()
    signInAs({ role: 'admin', permissions: ['notifications:send'] })
  })

  it('shows a skeleton while loading', () => {
    renderWithGraphQL(<AdminNotificationsPage />, {
      handlers: { AdminNotifications: () => PENDING },
    })
    expect(screen.getByRole('heading', { name: 'Notifications' })).toBeInTheDocument()
    expect(screen.getByLabelText('Loading')).toBeInTheDocument()
  })

  it('shows the error with a retry', async () => {
    let fail = true
    renderWithGraphQL(<AdminNotificationsPage />, {
      handlers: {
        AdminNotifications: () => (fail ? new GqlError('Forbidden') : page([row('n1', 'Hello')])),
      },
    })
    expect(await screen.findByRole('alert')).toHaveTextContent('Forbidden')
    fail = false
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('Hello')).toBeInTheDocument()
  })

  it('shows an empty state', async () => {
    renderWithGraphQL(<AdminNotificationsPage />, { handlers: { AdminNotifications: page([]) } })
    expect(await screen.findByText('Nothing here yet')).toBeInTheDocument()
  })

  it('lists sent notifications and searches on the server', async () => {
    const { calls } = renderWithGraphQL(<AdminNotificationsPage />, {
      handlers: {
        AdminNotifications: page([
          row('n1', 'Maintenance', { body: 'Down at 2am' }),
          row('n2', 'Welcome', { user: null, readAt: '2026-03-02T10:00:00Z' }),
        ]),
      },
    })
    expect(await screen.findByText('Maintenance')).toBeInTheDocument()
    expect(screen.getByText('Down at 2am')).toBeInTheDocument()
    expect(screen.getByText('ada@x.io')).toBeInTheDocument()
    expect(screen.getByText('Unread')).toBeInTheDocument()
    expect(callsTo(calls, 'AdminNotifications')[0]).toEqual({
      filter: { search: null, unreadOnly: false },
      offset: 0,
      limit: 20,
    })
    await userEvent.type(screen.getByRole('searchbox', { name: 'Search title or text' }), 'maint')
    await waitFor(() =>
      expect(callsTo(calls, 'AdminNotifications').at(-1)).toMatchObject({
        filter: { search: 'maint' },
        offset: 0,
      }),
    )
  })

  it('sends a notification to one user', async () => {
    const send = vi.fn(() => ({ sendNotification: { id: 'n9' } }))
    renderWithGraphQL(<AdminNotificationsPage />, {
      handlers: { AdminNotifications: page([]), SendNotification: send },
    })
    await userEvent.click(await screen.findByRole('button', { name: /Send to a user/ }))
    const dialog = await screen.findByRole('dialog', { name: 'Send a notification' })
    const submit = within(dialog).getByRole('button', { name: 'Send' })
    await userEvent.type(within(dialog).getByLabelText('User id'), 'not-a-uuid')
    await userEvent.type(within(dialog).getByLabelText('Title'), 'Hi')
    expect(submit).toBeDisabled()
    await userEvent.clear(within(dialog).getByLabelText('User id'))
    await userEvent.type(within(dialog).getByLabelText('User id'), ` ${USER_ID} `)
    await userEvent.type(within(dialog).getByLabelText('Message'), 'Body text')
    expect(submit).toBeEnabled()
    await userEvent.click(submit)
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('Notification sent'))
    expect(send).toHaveBeenCalledWith({
      userId: USER_ID,
      input: { title: 'Hi', body: 'Body text', type: 'announcement' },
    })
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  })

  it('reports a failed send', async () => {
    renderWithGraphQL(<AdminNotificationsPage />, {
      handlers: { AdminNotifications: page([]), SendNotification: new GqlError('User not found') },
    })
    await userEvent.click(await screen.findByRole('button', { name: /Send to a user/ }))
    const dialog = await screen.findByRole('dialog')
    await userEvent.type(within(dialog).getByLabelText('User id'), USER_ID)
    await userEvent.type(within(dialog).getByLabelText('Title'), 'Hi')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Send' }))
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith('User not found'))
    expect(screen.getByRole('dialog')).toBeInTheDocument()
  })

  it('broadcasts to an audience with an idempotency key', async () => {
    const send = vi.fn(() => ({
      sendBulkNotification: { idempotencyKey: 'k', created: 12 },
    }))
    renderWithGraphQL(<AdminNotificationsPage />, {
      handlers: { AdminNotifications: page([]), SendBulkNotification: send },
    })
    await userEvent.click(await screen.findByRole('button', { name: /Broadcast/ }))
    const dialog = await screen.findByRole('dialog', { name: 'Broadcast a notification' })
    const submit = within(dialog).getByRole('button', { name: 'Send to audience' })
    expect(submit).toBeDisabled()
    await userEvent.type(within(dialog).getByLabelText('Title'), ' New feature ')
    await userEvent.type(within(dialog).getByLabelText('Plan code (optional)'), 'monthly')
    await userEvent.click(within(dialog).getByRole('checkbox', { name: 'Verified users only' }))
    await userEvent.click(submit)
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('Broadcast sent'))
    expect(send).toHaveBeenCalledWith({
      input: { title: 'New feature', body: null, type: 'announcement' },
      audience: { role: null, planCode: 'monthly', verifiedOnly: true },
      idempotencyKey: expect.any(String),
    })
  })
})
