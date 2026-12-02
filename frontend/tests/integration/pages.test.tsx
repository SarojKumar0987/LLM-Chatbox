import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import LoginPage from '@/features/auth/pages/LoginPage'
import RolesPage from '@/features/admin/roles/RolesPage'
import PricingPage from '@/features/subscriptions/pages/PricingPage'
import { PermissionsQuery, RolesQuery } from '@/graphql/queries/admin'
import { PlansQuery, SubscriptionOverviewQuery } from '@/graphql/queries'
import { refreshTokenStorage, useAuthStore } from '@/stores/authStore'

import { renderWithProviders, signInAs } from '../utils'

const plan = (
  code: string,
  name: string,
  price: string,
  billingInterval: 'MONTH' | 'YEAR',
  sortOrder: number,
) => ({
  __typename: 'Plan' as const,
  id: `plan-${code}`,
  code,
  name,
  description: null,
  price,
  currency: 'INR',
  billingInterval,
  validity: '1 month',
  dailyMessageLimit: code === 'free' ? 20 : null,
  dailyTokenLimit: null,
  monthlyTokenLimit: code === 'free' ? 100000 : 5000000,
  monthlyCostLimit: null,
  features: code === 'free' ? {} : { rag: 'true' },
  modelIds: [],
  providers: ['anthropic'],
  isActive: true,
  sortOrder,
})

const subscription = {
  __typename: 'PlanSubscriptionDetail' as const,
  id: 'sub-1',
  status: 'ACTIVE' as const,
  provider: null,
  price: null,
  currency: null,
  billingInterval: null,
  currentPeriodStart: '2026-11-01T00:00:00Z',
  currentPeriodEnd: null,
  autoRenew: false,
  cancelAtPeriodEnd: false,
  canceledAt: null,
  endedAt: null,
  endReason: null,
  scheduledPlanId: null,
  renewsSubscriptionId: null,
  isUnlimited: true,
  remainingDays: null,
  createdAt: '2026-11-01T00:00:00Z',
  plan: {
    __typename: 'PlanSummary' as const,
    id: 'plan-free',
    code: 'free',
    name: 'Free',
    billingInterval: 'MONTH' as const,
  },
}

describe('pricing page', () => {
  beforeEach(() => signInAs({}))

  it('shows plans from the server with monthly / yearly options', async () => {
    renderWithProviders(<PricingPage />, {
      mocks: [
        {
          request: { query: PlansQuery },
          result: {
            data: {
              plans: [
                plan('free', 'Free', '0.00', 'MONTH', 0),
                plan('monthly', 'Pro Monthly', '499.00', 'MONTH', 1),
                plan('yearly', 'Pro Yearly', '4999.00', 'YEAR', 2),
              ],
            },
          },
        },
        {
          request: { query: SubscriptionOverviewQuery },
          result: { data: { currentSubscription: subscription, pendingSubscription: null } },
        },
      ],
    })
    expect(await screen.findByText('Pro Monthly')).toBeInTheDocument()
    expect(screen.queryByText('Pro Yearly')).not.toBeInTheDocument()
    expect(await screen.findByText('Current')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Upgrade' })).toBeInTheDocument()
    expect(screen.getByText('20 messages a day')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('tab', { name: 'Yearly' }))
    expect(await screen.findByText('Pro Yearly')).toBeInTheDocument()
    expect(screen.queryByText('Pro Monthly')).not.toBeInTheDocument()
  })
})

describe('roles page', () => {
  const mocks = [
    {
      request: { query: RolesQuery },
      result: {
        data: {
          roles: [
            {
              __typename: 'Role' as const,
              id: 'r1',
              name: 'support',
              description: 'Read-only help',
              createdAt: '2026-01-01T00:00:00Z',
              permissions: [{ __typename: 'Permission' as const, id: 'p1', name: 'users:read' }],
            },
          ],
        },
      },
    },
    {
      request: { query: PermissionsQuery, variables: { offset: 0, limit: 100 } },
      result: {
        data: { permissions: { __typename: 'PermissionPage' as const, total: 0, items: [] } },
      },
    },
  ]

  it('hides role changes from admins who are not Super Admins', async () => {
    signInAs({ role: 'admin', permissions: ['roles:manage', 'users:read'] })
    renderWithProviders(<RolesPage />, { mocks })
    expect(await screen.findByText('users:read')).toBeInTheDocument()
    expect(screen.getByText('Only Super Admins can change roles.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /New role/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Edit permissions' })).not.toBeInTheDocument()
  })

  it('lets Super Admins manage roles', async () => {
    signInAs({ role: 'super_admin', permissions: ['*'] })
    renderWithProviders(<RolesPage />, { mocks })
    expect(await screen.findByRole('button', { name: /New role/ })).toBeInTheDocument()
    expect(await screen.findByRole('button', { name: 'Edit permissions' })).toBeInTheDocument()
  })
})

describe('login page', () => {
  const fetchMock = vi.fn()
  beforeEach(() => {
    signInAs(null)
    vi.stubGlobal('fetch', fetchMock)
  })
  afterEach(() => {
    vi.unstubAllGlobals()
    fetchMock.mockReset()
  })

  function respond(data: unknown) {
    return Promise.resolve(
      new Response(JSON.stringify(data), { headers: { 'Content-Type': 'application/json' } }),
    )
  }

  it('validates input before calling the server', async () => {
    renderWithProviders(<LoginPage />)
    await userEvent.click(screen.getByRole('button', { name: 'Continue' }))
    expect(await screen.findByText('Enter a valid email address')).toBeInTheDocument()
    expect(screen.queryByLabelText('Password')).not.toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Email'), 'user@example.com')
    await userEvent.click(screen.getByRole('button', { name: 'Continue' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Log in' }))
    expect(await screen.findByText('Enter your password')).toBeInTheDocument()
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('signs in, keeps the access token in memory and opens the chat', async () => {
    fetchMock
      .mockImplementationOnce(() =>
        respond({
          data: { login: { accessToken: 'access-1', refreshToken: 'refresh-1', expiresIn: 1800 } },
        }),
      )
      .mockImplementationOnce(() =>
        respond({
          data: {
            me: {
              id: 'u1',
              email: 'user@example.com',
              fullName: 'Ada',
              isActive: true,
              isVerified: true,
              role: 'user',
              permissions: [],
              lastLoginAt: null,
              createdAt: '2026-01-01T00:00:00Z',
            },
          },
        }),
      )
    renderWithProviders(
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/chat" element={<p>chat page</p>} />
      </Routes>,
      { route: '/login' },
    )
    await userEvent.type(screen.getByLabelText('Email'), 'user@example.com')
    await userEvent.click(screen.getByRole('button', { name: 'Continue' }))
    await userEvent.type(await screen.findByLabelText('Password'), 'password123')
    await userEvent.click(screen.getByRole('button', { name: 'Log in' }))
    expect(await screen.findByText('chat page')).toBeInTheDocument()
    const state = useAuthStore.getState()
    expect(state.accessToken).toBe('access-1')
    expect(state.user?.email).toBe('user@example.com')
    expect(refreshTokenStorage.get()).toBe('refresh-1')
    expect(localStorage.getItem('llmchat.session')).toBeNull()
    const meCall = fetchMock.mock.calls[1]?.[1] as RequestInit
    expect((meCall.headers as Record<string, string>).Authorization).toBe('Bearer access-1')
  })

  it('shows the server error for wrong credentials', async () => {
    fetchMock.mockImplementationOnce(() =>
      respond({
        errors: [{ message: 'Invalid email or password', extensions: { code: 'UNAUTHENTICATED' } }],
      }),
    )
    renderWithProviders(<LoginPage />)
    await userEvent.type(screen.getByLabelText('Email'), 'user@example.com')
    await userEvent.click(screen.getByRole('button', { name: 'Continue' }))
    await userEvent.type(await screen.findByLabelText('Password'), 'wrong-password')
    await userEvent.click(screen.getByRole('button', { name: 'Log in' }))
    await waitFor(() =>
      expect(screen.getByRole('alert')).toHaveTextContent('Invalid email or password'),
    )
    expect(useAuthStore.getState().accessToken).toBeNull()
  })
})
