import { MockedProvider } from '@apollo/client/testing/react'
import type { MockLink } from '@apollo/client/testing'
import { render, type RenderOptions } from '@testing-library/react'
import type { ReactElement, ReactNode } from 'react'
import { MemoryRouter } from 'react-router-dom'

import { TooltipProvider } from '@/components/ui/tooltip'
import { useAuthStore, type SessionUser } from '@/stores/authStore'

export const testUser: SessionUser = {
  id: '00000000-0000-0000-0000-000000000001',
  email: 'user@example.com',
  fullName: 'Test User',
  isVerified: true,
  role: 'user',
  permissions: [],
}

export function signInAs(user: Partial<SessionUser> | null) {
  if (!user) {
    useAuthStore.setState({
      user: null,
      status: 'anonymous',
      accessToken: null,
      sessionExpired: false,
    })
    return
  }
  useAuthStore.setState({
    user: { ...testUser, ...user },
    status: 'authenticated',
    accessToken: 'test-token',
    expiresAt: Date.now() + 600_000,
    sessionExpired: false,
  })
}

interface Options extends Omit<RenderOptions, 'wrapper'> {
  mocks?: MockLink.MockedResponse[]
  route?: string
}

export function renderWithProviders(
  ui: ReactElement,
  { mocks = [], route = '/', ...options }: Options = {},
) {
  function Wrapper({ children }: { children: ReactNode }) {
    return (
      <MockedProvider mocks={mocks}>
        <TooltipProvider>
          <MemoryRouter initialEntries={[route]}>{children}</MemoryRouter>
        </TooltipProvider>
      </MockedProvider>
    )
  }
  return render(ui, { wrapper: Wrapper, ...options })
}
