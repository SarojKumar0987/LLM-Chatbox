import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const toast = vi.hoisted(() =>
  Object.assign(vi.fn(), { success: vi.fn(), error: vi.fn(), info: vi.fn(), message: vi.fn() }),
)
vi.mock('sonner', () => ({ toast, Toaster: () => null }))

import ProfilePage from '@/features/profile/pages/ProfilePage'
import SettingsPage from '@/features/settings/pages/SettingsPage'
import type { UpdateMeMutation } from '@/graphql/generated/graphql'
import { useAuthStore } from '@/stores/authStore'
import { useThemeStore } from '@/stores/themeStore'

import { GqlError, renderWithGraphQL } from '../apollo'
import { signInAs, testUser } from '../utils'

const fetchMock = vi.fn()

beforeEach(() => {
  toast.success.mockReset()
  toast.error.mockReset()
  fetchMock.mockReset()
  // Nothing here may reach the network.
  vi.stubGlobal('fetch', fetchMock)
})
afterEach(() => vi.unstubAllGlobals())

function renderSettings(handlers = {}) {
  return renderWithGraphQL(<SettingsPage />, {
    handlers,
    route: '/account/settings',
    path: '/account/settings',
    extraRoutes: ['/login'],
  })
}

describe('settings page', () => {
  beforeEach(() => {
    signInAs({})
    useThemeStore.setState({ theme: 'system' })
  })

  it('validates the password form before calling the server', async () => {
    const change = vi.fn()
    renderSettings({ ChangePassword: change })
    await userEvent.click(screen.getByRole('button', { name: 'Change password' }))
    expect(await screen.findByText('Enter your current password')).toBeInTheDocument()
    expect(screen.getByText('At least 8 characters')).toBeInTheDocument()

    await userEvent.type(screen.getByLabelText('Current password'), 'old-password')
    await userEvent.type(screen.getByLabelText('New password'), 'new-password-1')
    await userEvent.type(screen.getByLabelText('Confirm new password'), 'something-else')
    await userEvent.click(screen.getByRole('button', { name: 'Change password' }))
    expect(await screen.findByText("Passwords don't match")).toBeInTheDocument()
    expect(change).not.toHaveBeenCalled()
  })

  it('changes the password, then signs out', async () => {
    const change = vi.fn(() => ({ changePassword: { success: true, message: 'ok' } }))
    renderSettings({ ChangePassword: change })
    await userEvent.type(screen.getByLabelText('Current password'), 'old-password')
    await userEvent.type(screen.getByLabelText('New password'), 'new-password-1')
    await userEvent.type(screen.getByLabelText('Confirm new password'), 'new-password-1')
    await userEvent.click(screen.getByRole('button', { name: 'Change password' }))
    expect(await screen.findByText('page: /login')).toBeInTheDocument()
    expect(change).toHaveBeenCalledWith({
      input: { currentPassword: 'old-password', newPassword: 'new-password-1' },
    })
    expect(toast.success).toHaveBeenCalledWith('Password changed. Please sign in again.')
    expect(useAuthStore.getState().status).toBe('anonymous')
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('shows the server error for a wrong current password', async () => {
    renderSettings({ ChangePassword: new GqlError('Current password is incorrect') })
    await userEvent.type(screen.getByLabelText('Current password'), 'wrong-password')
    await userEvent.type(screen.getByLabelText('New password'), 'new-password-1')
    await userEvent.type(screen.getByLabelText('Confirm new password'), 'new-password-1')
    await userEvent.click(screen.getByRole('button', { name: 'Change password' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Current password is incorrect')
    expect(useAuthStore.getState().status).toBe('authenticated')
  })

  it('signs out of every device', async () => {
    const logoutAll = vi.fn(() => ({ logoutAll: { success: true, message: 'Signed out' } }))
    renderSettings({ LogoutAll: logoutAll })
    await userEvent.click(screen.getByRole('button', { name: 'Sign out everywhere' }))
    const dialog = await screen.findByRole('alertdialog')
    expect(dialog).toHaveTextContent('Sign out of all devices?')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Sign out everywhere' }))
    expect(await screen.findByText('page: /login')).toBeInTheDocument()
    expect(logoutAll).toHaveBeenCalled()
    expect(useAuthStore.getState().user).toBeNull()
  })

  it('stays signed in when signing out everywhere fails', async () => {
    renderSettings({ LogoutAll: new GqlError('Try again later') })
    await userEvent.click(screen.getByRole('button', { name: 'Sign out everywhere' }))
    const dialog = await screen.findByRole('alertdialog')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Sign out everywhere' }))
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith('Try again later'))
    expect(useAuthStore.getState().status).toBe('authenticated')
  })

  it('switches the theme', async () => {
    renderSettings()
    await userEvent.click(screen.getByRole('tab', { name: 'Appearance' }))
    const group = await screen.findByRole('radiogroup', { name: 'Theme' })
    expect(within(group).getByRole('radio', { name: 'System' })).toHaveAttribute(
      'aria-checked',
      'true',
    )
    await userEvent.click(within(group).getByRole('radio', { name: 'Dark' }))
    expect(useThemeStore.getState().theme).toBe('dark')
    expect(within(group).getByRole('radio', { name: 'Dark' })).toHaveAttribute(
      'aria-checked',
      'true',
    )
  })
})

describe('profile page', () => {
  const me = (fullName: string | null): UpdateMeMutation => ({
    updateMe: {
      id: testUser.id,
      email: testUser.email,
      fullName,
      isActive: true,
      isVerified: true,
      role: 'user',
      permissions: [],
      lastLoginAt: null,
      createdAt: '2026-01-01T00:00:00Z',
    },
  })

  it('renders nothing without a signed-in user', () => {
    signInAs(null)
    const { container } = renderWithGraphQL(<ProfilePage />)
    expect(container).toBeEmptyDOMElement()
  })

  it('shows the account details', () => {
    signInAs({ fullName: 'Ada Lovelace', role: 'super_admin' })
    renderWithGraphQL(<ProfilePage />)
    expect(screen.getByText('AL')).toBeInTheDocument()
    expect(screen.getByText('Ada Lovelace')).toBeInTheDocument()
    expect(screen.getByLabelText('Verified')).toBeInTheDocument()
    expect(screen.getByText('Role: Super admin')).toBeInTheDocument()
    expect(screen.getByLabelText('Email')).toHaveValue(testUser.email)
    expect(screen.getByLabelText('Email')).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled()
  })

  it('links unverified users to email verification', () => {
    signInAs({ fullName: null, isVerified: false, role: null })
    renderWithGraphQL(<ProfilePage />)
    expect(screen.getByRole('heading', { name: testUser.email })).toBeInTheDocument()
    expect(screen.getByLabelText('Not verified')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Verify email' })).toHaveAttribute(
      'href',
      '/verify-email',
    )
    expect(screen.queryByText(/Role:/)).not.toBeInTheDocument()
  })

  it('saves the name and updates the session user', async () => {
    signInAs({ fullName: 'Ada' })
    const update = vi.fn(() => me('Ada Byron'))
    renderWithGraphQL(<ProfilePage />, { handlers: { UpdateMe: update } })
    const name = screen.getByLabelText('Name')
    await userEvent.clear(name)
    await userEvent.type(name, 'Ada Byron')
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('Profile saved'))
    expect(update).toHaveBeenCalledWith({ input: { fullName: 'Ada Byron' } })
    expect(useAuthStore.getState().user?.fullName).toBe('Ada Byron')
    expect(await screen.findByText('Ada Byron')).toBeInTheDocument()
  })

  it('clears the name', async () => {
    signInAs({ fullName: 'Ada' })
    const update = vi.fn(() => me(null))
    renderWithGraphQL(<ProfilePage />, { handlers: { UpdateMe: update } })
    await userEvent.clear(screen.getByLabelText('Name'))
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(update).toHaveBeenCalledWith({ input: { fullName: null } }))
    await waitFor(() => expect(useAuthStore.getState().user?.fullName).toBeNull())
  })

  it('rejects names that are too long', async () => {
    signInAs({ fullName: 'Ada' })
    const update = vi.fn()
    renderWithGraphQL(<ProfilePage />, { handlers: { UpdateMe: update } })
    const name = screen.getByLabelText('Name')
    await userEvent.clear(name)
    await userEvent.click(name)
    await userEvent.paste('x'.repeat(256))
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    expect(await screen.findByText('At most 255 characters')).toBeInTheDocument()
    expect(update).not.toHaveBeenCalled()
  })

  it('reports a failed save', async () => {
    signInAs({ fullName: 'Ada' })
    renderWithGraphQL(<ProfilePage />, { handlers: { UpdateMe: new GqlError('Name rejected') } })
    await userEvent.type(screen.getByLabelText('Name'), ' B')
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith('Name rejected'))
    expect(useAuthStore.getState().user?.fullName).toBe('Ada')
  })
})
