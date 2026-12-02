import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const toast = vi.hoisted(() =>
  Object.assign(vi.fn(), { success: vi.fn(), error: vi.fn(), info: vi.fn(), message: vi.fn() }),
)
vi.mock('sonner', () => ({ toast, Toaster: () => null }))

import UsersPage from '@/features/admin/users/UsersPage'
import type { AdminUsersQuery, RolesQuery } from '@/graphql/generated/graphql'

import { callsTo, GqlError, PENDING, renderWithGraphQL } from '../apollo'
import { signInAs, testUser } from '../utils'

type UserRow = AdminUsersQuery['users']['items'][number]

const user = (id: string, email: string, extra: Partial<UserRow> = {}): UserRow => ({
  id,
  email,
  fullName: null,
  isActive: true,
  isVerified: true,
  lastLoginAt: null,
  createdAt: '2026-01-05T10:00:00Z',
  role: { id: 'role-user', name: 'user' },
  ...extra,
})

const roles: RolesQuery = {
  roles: [
    {
      id: 'role-user',
      name: 'user',
      description: null,
      createdAt: '2026-01-01T00:00:00Z',
      permissions: [],
    },
    {
      id: 'role-admin',
      name: 'admin',
      description: null,
      createdAt: '2026-01-01T00:00:00Z',
      permissions: [],
    },
  ],
}

function usersData(items: UserRow[], total = items.length): AdminUsersQuery {
  return { users: { total, items } }
}

describe('admin users page', () => {
  beforeEach(() => {
    toast.success.mockReset()
    toast.error.mockReset()
    signInAs({ role: 'admin', permissions: ['users:read', 'users:write'] })
  })

  it('shows a loading skeleton while users load', () => {
    renderWithGraphQL(<UsersPage />, { handlers: { Roles: roles, AdminUsers: () => PENDING } })
    expect(screen.getByRole('heading', { name: 'Users' })).toBeInTheDocument()
    expect(screen.getByLabelText('Loading')).toBeInTheDocument()
  })

  it('shows the server error with a retry button', async () => {
    let fail = true
    renderWithGraphQL(<UsersPage />, {
      handlers: {
        Roles: roles,
        AdminUsers: () => (fail ? new GqlError('Not allowed') : usersData([user('u1', 'a@x.io')])),
      },
    })
    expect(await screen.findByRole('alert')).toHaveTextContent('Not allowed')
    fail = false
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('a@x.io')).toBeInTheDocument()
  })

  it('shows an empty state when no user matches', async () => {
    renderWithGraphQL(<UsersPage />, { handlers: { Roles: roles, AdminUsers: usersData([]) } })
    expect(await screen.findByText('Nothing here yet')).toBeInTheDocument()
  })

  it('lists users with role, status and pagination', async () => {
    const { calls } = renderWithGraphQL(<UsersPage />, {
      handlers: {
        Roles: roles,
        AdminUsers: (v) =>
          usersData(
            v.offset === 0
              ? [
                  user('u1', 'ada@x.io', {
                    fullName: 'Ada Lovelace',
                    role: { id: 'r', name: 'super_admin' },
                  }),
                  user('u2', 'bob@x.io', { isActive: false, isVerified: false }),
                ]
              : [user('u3', 'cy@x.io')],
            45,
          ),
      },
    })
    expect(await screen.findByText('Ada Lovelace')).toBeInTheDocument()
    expect(screen.getByText('Super admin')).toBeInTheDocument()
    expect(screen.getByText('bob@x.io')).toBeInTheDocument()
    expect(screen.getByText('1–20 of 45')).toBeInTheDocument()
    expect(callsTo(calls, 'AdminUsers')[0]).toMatchObject({
      filter: { search: null, role: null, isActive: null, isVerified: null },
      sort: { field: 'CREATED_AT', direction: 'DESC' },
      offset: 0,
      limit: 20,
    })
    await userEvent.click(screen.getByRole('button', { name: 'Next page' }))
    expect(await screen.findByText('cy@x.io')).toBeInTheDocument()
    expect(callsTo(calls, 'AdminUsers').at(-1)).toMatchObject({ offset: 20 })
  })

  it('searches on the server after typing', async () => {
    const { calls } = renderWithGraphQL(<UsersPage />, {
      handlers: { Roles: roles, AdminUsers: usersData([user('u1', 'a@x.io')]) },
    })
    await screen.findByText('a@x.io')
    await userEvent.type(screen.getByRole('searchbox', { name: 'Search email or name' }), 'ada')
    await waitFor(() =>
      expect(callsTo(calls, 'AdminUsers').at(-1)).toMatchObject({ filter: { search: 'ada' } }),
    )
  })

  it('hides management actions without users:write', async () => {
    signInAs({ role: 'support', permissions: ['users:read'] })
    renderWithGraphQL(<UsersPage />, {
      handlers: { Roles: roles, AdminUsers: usersData([user('u1', 'a@x.io')]) },
    })
    await screen.findByText('a@x.io')
    expect(screen.queryByRole('button', { name: /Add user/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Actions for a@x.io' })).not.toBeInTheDocument()
  })

  it('creates a user', async () => {
    const created = vi.fn(() => ({ createUser: user('u9', 'new@x.io') }))
    renderWithGraphQL(<UsersPage />, {
      handlers: { Roles: roles, AdminUsers: usersData([]), CreateUser: created },
    })
    await userEvent.click(await screen.findByRole('button', { name: /Add user/ }))
    const dialog = await screen.findByRole('dialog')
    const submit = within(dialog).getByRole('button', { name: 'Save' })
    expect(submit).toBeDisabled()
    await userEvent.type(within(dialog).getByLabelText('Email'), 'new@x.io')
    await userEvent.type(within(dialog).getByLabelText('Temporary password'), 'password123')
    await userEvent.type(within(dialog).getByLabelText('Name'), '  ')
    await userEvent.click(submit)
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('User created'))
    expect(created).toHaveBeenCalledWith({
      input: {
        email: 'new@x.io',
        password: 'password123',
        fullName: null,
        role: 'user',
        isActive: true,
      },
    })
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  })

  it('reports a failed create and keeps the dialog open', async () => {
    renderWithGraphQL(<UsersPage />, {
      handlers: {
        Roles: roles,
        AdminUsers: usersData([]),
        CreateUser: new GqlError('Email already registered'),
      },
    })
    await userEvent.click(await screen.findByRole('button', { name: /Add user/ }))
    const dialog = await screen.findByRole('dialog')
    await userEvent.type(within(dialog).getByLabelText('Email'), 'dup@x.io')
    await userEvent.type(within(dialog).getByLabelText('Temporary password'), 'password123')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith('Email already registered'))
    expect(screen.getByRole('dialog')).toBeInTheDocument()
  })

  it('edits, signs out and deactivates a user from the row menu', async () => {
    const update = vi.fn(() => ({ updateUser: user('u2', 'bob@x.io') }))
    const revoke = vi.fn(() => ({ revokeUserSessions: 2 }))
    const remove = vi.fn(() => ({ deleteUser: true }))
    renderWithGraphQL(<UsersPage />, {
      handlers: {
        Roles: roles,
        AdminUsers: usersData([user('u2', 'bob@x.io', { fullName: 'Bob' })]),
        UpdateUser: update,
        RevokeUserSessions: revoke,
        DeleteUser: remove,
      },
    })
    const menu = await screen.findByRole('button', { name: 'Actions for bob@x.io' })

    await userEvent.click(menu)
    await userEvent.click(await screen.findByRole('menuitem', { name: /Edit/ }))
    const dialog = await screen.findByRole('dialog', { name: 'Edit bob@x.io' })
    const name = within(dialog).getByLabelText('Name')
    await userEvent.clear(name)
    await userEvent.type(name, 'Robert')
    await userEvent.click(within(dialog).getByRole('checkbox', { name: 'Active' }))
    await userEvent.click(within(dialog).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('User updated'))
    expect(update).toHaveBeenCalledWith({
      id: 'u2',
      input: { fullName: 'Robert', role: null, isActive: false, isVerified: null },
    })

    await userEvent.click(menu)
    await userEvent.click(await screen.findByRole('menuitem', { name: /Sign out everywhere/ }))
    const confirmRevoke = await screen.findByRole('alertdialog')
    await userEvent.click(within(confirmRevoke).getByRole('button', { name: 'Sign out' }))
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('Sessions revoked'))
    expect(revoke).toHaveBeenCalledWith({ userId: 'u2' })

    await waitFor(() => expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument())
    await userEvent.click(menu)
    await userEvent.click(await screen.findByRole('menuitem', { name: /Deactivate/ }))
    const confirmDeactivate = await screen.findByRole('alertdialog')
    expect(confirmDeactivate).toHaveTextContent('Deactivate bob@x.io?')
    await userEvent.click(within(confirmDeactivate).getByRole('button', { name: 'Deactivate' }))
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('User deactivated'))
    expect(remove).toHaveBeenCalledWith({ id: 'u2' })
  })

  it('does not offer to deactivate your own account', async () => {
    renderWithGraphQL(<UsersPage />, {
      handlers: { Roles: roles, AdminUsers: usersData([user(testUser.id, testUser.email)]) },
    })
    await userEvent.click(
      await screen.findByRole('button', { name: `Actions for ${testUser.email}` }),
    )
    expect(await screen.findByRole('menuitem', { name: /Edit/ })).toBeInTheDocument()
    expect(screen.queryByRole('menuitem', { name: /Deactivate/ })).not.toBeInTheDocument()
  })
})
