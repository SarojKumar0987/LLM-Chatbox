import { render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('@/features/notifications/hooks/useNotificationStream', () => ({
  useNotificationStream: () => undefined,
}))

import { Can } from '@/components/common/Can'
import { GuestRoute } from '@/routes/GuestRoute'
import { PermissionRoute } from '@/routes/PermissionRoute'
import { ProtectedRoute } from '@/routes/ProtectedRoute'
import { useAuthStore } from '@/stores/authStore'

import { signInAs } from '../utils'

function app(start: string) {
  return render(
    <MemoryRouter initialEntries={[start]}>
      <Routes>
        <Route path="/login" element={<p>login page</p>} />
        <Route path="/session-expired" element={<p>expired page</p>} />
        <Route path="/unauthorized" element={<p>unauthorized page</p>} />
        <Route path="/chat" element={<p>chat page</p>} />
        <Route element={<GuestRoute />}>
          <Route path="/register" element={<p>register page</p>} />
        </Route>
        <Route element={<ProtectedRoute />}>
          <Route path="/private" element={<p>private page</p>} />
          <Route element={<PermissionRoute anyOf={['users:read']} />}>
            <Route path="/admin/users" element={<p>users page</p>} />
          </Route>
        </Route>
      </Routes>
    </MemoryRouter>,
  )
}

describe('route guards', () => {
  beforeEach(() => signInAs(null))

  it('sends anonymous users to login', () => {
    app('/private')
    expect(screen.getByText('login page')).toBeInTheDocument()
  })

  it('shows "session expired" after a failed refresh', () => {
    useAuthStore.setState({ status: 'anonymous', sessionExpired: true })
    app('/private')
    expect(screen.getByText('expired page')).toBeInTheDocument()
  })

  it('waits while the session is being restored', () => {
    useAuthStore.setState({ status: 'unknown' })
    app('/private')
    expect(screen.getByRole('status', { name: 'Loading' })).toBeInTheDocument()
  })

  it('lets signed-in users in and keeps them off guest pages', () => {
    signInAs({})
    app('/private')
    expect(screen.getByText('private page')).toBeInTheDocument()
    app('/register')
    expect(screen.getByText('chat page')).toBeInTheDocument()
  })

  it('requires the permission for admin routes', () => {
    signInAs({ permissions: [] })
    app('/admin/users')
    expect(screen.getByText('unauthorized page')).toBeInTheDocument()
  })

  it('allows holders of the permission and Super Admins', () => {
    signInAs({ permissions: ['users:read'] })
    app('/admin/users')
    expect(screen.getByText('users page')).toBeInTheDocument()
    signInAs({ permissions: ['*'] })
    app('/admin/users')
    expect(screen.getAllByText('users page').length).toBeGreaterThan(0)
  })
})

describe('<Can>', () => {
  it('hides actions without the permission', () => {
    signInAs({ permissions: ['users:read'] })
    render(
      <>
        <Can permission="users:write">
          <button type="button">Edit</button>
        </Can>
        <Can permission={['users:read', 'x:y']}>
          <button type="button">View</button>
        </Can>
      </>,
    )
    expect(screen.queryByRole('button', { name: 'Edit' })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'View' })).toBeInTheDocument()
  })
})
