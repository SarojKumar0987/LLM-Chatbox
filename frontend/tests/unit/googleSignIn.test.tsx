import { render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import type { env } from '@/config/env'

vi.mock('@/config/env', async (importOriginal) => {
  const actual = await importOriginal<{ env: typeof env }>()
  return { env: { ...actual.env, googleClientId: 'test-client.apps.googleusercontent.com' } }
})

import { GoogleSignInButton } from '@/features/auth/components/GoogleSignInButton'

type Callback = (response: { credential?: string }) => void

function stubGoogle() {
  const google = {
    callback: null as Callback | null,
    initialize: vi.fn((options: { client_id: string; callback: Callback }) => {
      google.callback = options.callback
    }),
    renderButton: vi.fn(),
  }
  window.google = { accounts: { id: google } }
  return google
}

describe('GoogleSignInButton', () => {
  afterEach(() => {
    delete window.google
  })

  it("renders Google's button with the configured client id", async () => {
    const google = stubGoogle()
    render(<GoogleSignInButton mode="signup" onCredential={vi.fn()} onError={vi.fn()} />)
    await waitFor(() => expect(google.renderButton).toHaveBeenCalled())
    expect(google.initialize.mock.calls[0]?.[0]).toMatchObject({
      client_id: 'test-client.apps.googleusercontent.com',
      ux_mode: 'popup',
      auto_select: false,
    })
    expect(google.renderButton.mock.calls[0]?.[1]).toMatchObject({ text: 'signup_with' })
  })

  it('hands the ID token to the caller, and reports a cancelled sign-in', async () => {
    const google = stubGoogle()
    const onCredential = vi.fn(() => Promise.resolve())
    const onError = vi.fn()
    render(<GoogleSignInButton mode="signin" onCredential={onCredential} onError={onError} />)
    await waitFor(() => expect(google.callback).not.toBeNull())
    google.callback?.({ credential: 'id-token-123' })
    expect(onCredential).toHaveBeenCalledWith('id-token-123')
    google.callback?.({})
    expect(onError).toHaveBeenCalledWith('Google sign-in was cancelled')
    await waitFor(() =>
      expect(screen.getByTestId('google-signin').parentElement).toHaveAttribute(
        'aria-busy',
        'false',
      ),
    )
  })
})
