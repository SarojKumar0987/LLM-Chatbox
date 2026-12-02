import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const toast = vi.hoisted(() =>
  Object.assign(vi.fn(), { success: vi.fn(), error: vi.fn(), info: vi.fn(), message: vi.fn() }),
)
vi.mock('sonner', () => ({ toast, Toaster: () => null }))

import PermissionsPage from '@/features/admin/permissions/PermissionsPage'
import type { AdminPermissionsQuery } from '@/graphql/generated/graphql'

import { callsTo, GqlError, PENDING, renderWithGraphQL } from '../apollo'
import { signInAs } from '../utils'

type Permission = AdminPermissionsQuery['permissions']['items'][number]

const permission = (id: string, name: string, isBuiltIn: boolean): Permission => ({
  id,
  name,
  description: isBuiltIn ? 'Used by the API' : null,
  isBuiltIn,
})

const permissionsData = (items: Permission[]): AdminPermissionsQuery => ({
  permissions: { total: items.length, items },
})

const sample = permissionsData([
  permission('p1', 'users:read', true),
  permission('p2', 'reports:export', false),
])

describe('admin permissions page', () => {
  beforeEach(() => {
    toast.success.mockReset()
    toast.error.mockReset()
    signInAs({ role: 'super_admin', permissions: ['*'] })
  })

  it('shows a loading skeleton', () => {
    renderWithGraphQL(<PermissionsPage />, { handlers: { AdminPermissions: () => PENDING } })
    expect(screen.getByRole('heading', { name: 'Permissions' })).toBeInTheDocument()
    expect(screen.getByLabelText('Loading')).toBeInTheDocument()
  })

  it('shows errors with a retry', async () => {
    let fail = true
    renderWithGraphQL(<PermissionsPage />, {
      handlers: { AdminPermissions: () => (fail ? new GqlError('Forbidden') : sample) },
    })
    expect(await screen.findByRole('alert')).toHaveTextContent('Forbidden')
    fail = false
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('users:read')).toBeInTheDocument()
  })

  it('shows an empty state', async () => {
    renderWithGraphQL(<PermissionsPage />, { handlers: { AdminPermissions: permissionsData([]) } })
    expect(await screen.findByText('Nothing here yet')).toBeInTheDocument()
  })

  it('lists built-in and custom permissions; only custom ones can be deleted', async () => {
    const { calls } = renderWithGraphQL(<PermissionsPage />, {
      handlers: { AdminPermissions: sample },
    })
    expect(await screen.findByText('users:read')).toBeInTheDocument()
    expect(screen.getByText('Used by the API')).toBeInTheDocument()
    expect(screen.getByText('Built-in')).toBeInTheDocument()
    expect(screen.getByText('Custom')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Delete users:read' })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Delete reports:export' })).toBeInTheDocument()
    expect(callsTo(calls, 'AdminPermissions')[0]).toEqual({ search: null, offset: 0, limit: 100 })
  })

  it('searches on the server', async () => {
    const { calls } = renderWithGraphQL(<PermissionsPage />, {
      handlers: { AdminPermissions: sample },
    })
    await screen.findByText('users:read')
    await userEvent.type(screen.getByRole('searchbox', { name: 'Search permissions' }), 'report')
    await waitFor(() =>
      expect(callsTo(calls, 'AdminPermissions').at(-1)).toEqual({
        search: 'report',
        offset: 0,
        limit: 100,
      }),
    )
  })

  it('is read-only for admins who are not Super Admins', async () => {
    signInAs({ role: 'admin', permissions: ['roles:manage'] })
    renderWithGraphQL(<PermissionsPage />, { handlers: { AdminPermissions: sample } })
    await screen.findByText('reports:export')
    expect(screen.queryByRole('button', { name: /New permission/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Delete reports:export' })).not.toBeInTheDocument()
  })

  it('creates a permission named resource:action', async () => {
    const create = vi.fn(() => ({ createPermission: { id: 'p9', name: 'billing:export' } }))
    renderWithGraphQL(<PermissionsPage />, {
      handlers: { AdminPermissions: sample, CreatePermission: create },
    })
    await userEvent.click(await screen.findByRole('button', { name: /New permission/ }))
    const dialog = await screen.findByRole('dialog', { name: 'New permission' })
    const save = within(dialog).getByRole('button', { name: 'Save' })
    const name = within(dialog).getByLabelText('Name')
    await userEvent.type(name, 'billing')
    expect(save).toBeDisabled()
    await userEvent.type(name, ':EXPORT')
    expect(name).toHaveValue('billing:export')
    expect(save).toBeEnabled()
    await userEvent.type(within(dialog).getByLabelText('Description'), 'Export billing')
    await userEvent.click(save)
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('Permission created'))
    expect(create).toHaveBeenCalledWith({
      input: { name: 'billing:export', description: 'Export billing' },
    })
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    // The form starts empty the next time.
    await userEvent.click(screen.getByRole('button', { name: /New permission/ }))
    expect(within(await screen.findByRole('dialog')).getByLabelText('Name')).toHaveValue('')
  })

  it('keeps the form when creating fails', async () => {
    renderWithGraphQL(<PermissionsPage />, {
      handlers: { AdminPermissions: sample, CreatePermission: new GqlError('Already exists') },
    })
    await userEvent.click(await screen.findByRole('button', { name: /New permission/ }))
    const dialog = await screen.findByRole('dialog')
    await userEvent.type(within(dialog).getByLabelText('Name'), 'users:read')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith('Already exists'))
    expect(within(screen.getByRole('dialog')).getByLabelText('Name')).toHaveValue('users:read')
  })

  it('deletes a custom permission', async () => {
    const remove = vi.fn(() => ({ deletePermission: { success: true } }))
    renderWithGraphQL(<PermissionsPage />, {
      handlers: { AdminPermissions: sample, DeletePermission: remove },
    })
    await userEvent.click(await screen.findByRole('button', { name: 'Delete reports:export' }))
    const confirm = await screen.findByRole('alertdialog')
    expect(confirm).toHaveTextContent('It is removed from every role.')
    await userEvent.click(within(confirm).getByRole('button', { name: 'Delete' }))
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('Permission deleted'))
    expect(remove).toHaveBeenCalledWith({ id: 'p2' })
  })
})
