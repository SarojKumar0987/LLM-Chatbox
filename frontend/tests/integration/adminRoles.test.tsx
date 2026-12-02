import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const toast = vi.hoisted(() =>
  Object.assign(vi.fn(), { success: vi.fn(), error: vi.fn(), info: vi.fn(), message: vi.fn() }),
)
vi.mock('sonner', () => ({ toast, Toaster: () => null }))

import RolesPage from '@/features/admin/roles/RolesPage'
import type { AdminPermissionsQuery, RolesQuery } from '@/graphql/generated/graphql'

import { GqlError, PENDING, renderWithGraphQL } from '../apollo'
import { signInAs } from '../utils'

type Role = RolesQuery['roles'][number]

const role = (id: string, name: string, permissions: string[] = []): Role => ({
  id,
  name,
  description: null,
  createdAt: '2026-01-01T00:00:00Z',
  permissions: permissions.map((p) => ({ id: `perm-${p}`, name: p })),
})

const permissions: AdminPermissionsQuery = {
  permissions: {
    total: 2,
    items: [
      { id: 'perm-users:read', name: 'users:read', description: null, isBuiltIn: true },
      { id: 'perm-logs:read', name: 'logs:read', description: null, isBuiltIn: true },
    ],
  },
}

const roles: RolesQuery = {
  roles: [
    role('r0', 'super_admin'),
    role('r1', 'admin', ['users:read']),
    role('r2', 'support'),
    role('r3', 'billing_team', ['users:read']),
  ],
}

describe('admin roles page actions', () => {
  beforeEach(() => {
    toast.success.mockReset()
    toast.error.mockReset()
    signInAs({ role: 'super_admin', permissions: ['*'] })
  })

  it('shows a loading skeleton', () => {
    renderWithGraphQL(<RolesPage />, {
      handlers: { Roles: () => PENDING, AdminPermissions: permissions },
    })
    expect(screen.getByLabelText('Loading')).toBeInTheDocument()
  })

  it('shows errors with a retry and an empty state', async () => {
    let result: unknown = new GqlError('Roles unavailable')
    renderWithGraphQL(<RolesPage />, {
      handlers: { Roles: () => result, AdminPermissions: permissions },
    })
    expect(await screen.findByRole('alert')).toHaveTextContent('Roles unavailable')
    result = { roles: [] }
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('No roles')).toBeInTheDocument()
  })

  it('describes each role and locks the built-in admin roles', async () => {
    renderWithGraphQL(<RolesPage />, { handlers: { Roles: roles, AdminPermissions: permissions } })
    expect(await screen.findByText('All permissions')).toBeInTheDocument()
    expect(screen.getByText('Billing team')).toBeInTheDocument()
    expect(screen.getAllByText('Built-in')).toHaveLength(3)
    expect(screen.getByText('No permissions')).toBeInTheDocument()
    // support and billing_team are editable; only the custom role can be deleted.
    expect(screen.getAllByRole('button', { name: 'Edit permissions' })).toHaveLength(2)
    expect(screen.getAllByRole('button', { name: /Delete/ })).toHaveLength(1)
  })

  it('creates a role with permissions', async () => {
    const create = vi.fn(() => ({ createRole: { id: 'r9', name: 'auditor' } }))
    renderWithGraphQL(<RolesPage />, {
      handlers: { Roles: roles, AdminPermissions: permissions, CreateRole: create },
    })
    await screen.findByText('Billing team')
    await userEvent.click(screen.getByRole('button', { name: /New role/ }))
    const dialog = await screen.findByRole('dialog', { name: 'New role' })
    const save = within(dialog).getByRole('button', { name: 'Save' })
    expect(save).toBeDisabled()
    await userEvent.type(within(dialog).getByLabelText('Name'), 'Auditor')
    await userEvent.type(within(dialog).getByLabelText('Description'), 'Reads logs')
    await userEvent.click(within(dialog).getByRole('checkbox', { name: 'logs:read' }))
    await userEvent.click(save)
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('Role created'))
    expect(create).toHaveBeenCalledWith({
      input: { name: 'auditor', description: 'Reads logs', permissions: ['logs:read'] },
    })
  })

  it('replaces the permissions of a role', async () => {
    const assign = vi.fn(() => ({
      assignPermission: { id: 'r3', permissions: [{ id: 'perm-logs:read', name: 'logs:read' }] },
    }))
    renderWithGraphQL(<RolesPage />, {
      handlers: {
        Roles: { roles: [role('r3', 'billing_team', ['users:read'])] },
        AdminPermissions: permissions,
        AssignPermission: assign,
      },
    })
    await userEvent.click(await screen.findByRole('button', { name: 'Edit permissions' }))
    const dialog = await screen.findByRole('dialog', { name: 'Permissions of Billing team' })
    const usersRead = within(dialog).getByRole('checkbox', { name: 'users:read' })
    expect(usersRead).toBeChecked()
    await userEvent.click(usersRead)
    await userEvent.click(within(dialog).getByRole('checkbox', { name: 'logs:read' }))
    await userEvent.click(within(dialog).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('Permissions updated'))
    expect(assign).toHaveBeenCalledWith({ roleId: 'r3', permissions: ['logs:read'], replace: true })
  })

  it('deletes a custom role and reports a refusal', async () => {
    const remove = vi.fn(() => new GqlError('Role is still assigned to users'))
    renderWithGraphQL(<RolesPage />, {
      handlers: { Roles: roles, AdminPermissions: permissions, DeleteRole: remove },
    })
    await userEvent.click(await screen.findByRole('button', { name: /Delete/ }))
    const confirm = await screen.findByRole('alertdialog')
    expect(confirm).toHaveTextContent('Delete role billing_team?')
    await userEvent.click(within(confirm).getByRole('button', { name: 'Delete' }))
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith('Role is still assigned to users'))
    expect(remove).toHaveBeenCalledWith({ id: 'r3' })
  })
})
