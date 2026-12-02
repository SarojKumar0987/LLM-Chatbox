import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it } from 'vitest'

import { VerifyEmailPage } from '@/features/auth/pages/StatusPages'
import { RequestEmailVerificationMutation, VerifyEmailMutation } from '@/graphql/mutations'
import { useAuthStore } from '@/stores/authStore'

import { renderWithProviders, signInAs } from '../utils'

const result = (message: string) => ({ __typename: 'OperationResult', success: true, message })

describe('verify email page', () => {
  beforeEach(() => signInAs({ isVerified: false }))

  it('confirms the address from the emailed link', async () => {
    renderWithProviders(<VerifyEmailPage />, {
      route: '/verify-email?token=good',
      mocks: [
        {
          request: { query: VerifyEmailMutation, variables: { token: 'good' } },
          result: { data: { verifyEmail: result('Your email is verified') } },
        },
      ],
    })
    expect(await screen.findByText('Email verified')).toBeInTheDocument()
    expect(useAuthStore.getState().user?.isVerified).toBe(true)
  })

  it('shows the server message for an invalid link', async () => {
    renderWithProviders(<VerifyEmailPage />, {
      route: '/verify-email?token=bad',
      mocks: [
        {
          request: { query: VerifyEmailMutation, variables: { token: 'bad' } },
          result: {
            errors: [
              {
                message: 'Verification link is invalid or has expired',
                extensions: { code: 'BAD_REQUEST' },
              },
            ],
          },
        },
      ],
    })
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Verification link is invalid or has expired',
    )
    expect(useAuthStore.getState().user?.isVerified).toBe(false)
  })

  it('lets a signed-in user request a new link', async () => {
    let requested = false
    renderWithProviders(<VerifyEmailPage />, {
      route: '/verify-email',
      mocks: [
        {
          request: { query: RequestEmailVerificationMutation },
          result: () => {
            requested = true
            return {
              data: { requestEmailVerification: result('A verification link has been sent') },
            }
          },
        },
      ],
    })
    await userEvent.click(screen.getByRole('button', { name: /send verification link/i }))
    await waitFor(() => expect(requested).toBe(true))
  })

  it('asks signed-out visitors without a token to sign in', () => {
    signInAs(null)
    renderWithProviders(<VerifyEmailPage />, { route: '/verify-email' })
    expect(screen.getByRole('link', { name: 'Sign in' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /send/i })).not.toBeInTheDocument()
  })
})
