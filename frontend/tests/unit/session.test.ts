import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  getAccessToken,
  refreshAccessToken,
  restoreSession,
  signInWithGoogle,
} from '@/graphql/session'
import { refreshTokenStorage, useAuthStore } from '@/stores/authStore'

function respond(data: unknown) {
  return Promise.resolve(
    new Response(JSON.stringify(data), { headers: { 'Content-Type': 'application/json' } }),
  )
}

describe('token refresh', () => {
  const fetchMock = vi.fn()
  beforeEach(() => {
    vi.stubGlobal('fetch', fetchMock)
    useAuthStore.setState({
      accessToken: 'old',
      expiresAt: Date.now() - 1000,
      status: 'authenticated',
      sessionExpired: false,
    })
    refreshTokenStorage.set('refresh-1')
  })
  afterEach(() => {
    vi.unstubAllGlobals()
    fetchMock.mockReset()
  })

  it('shares one refresh between concurrent requests (refresh tokens are single-use)', async () => {
    fetchMock.mockImplementation(() =>
      respond({
        data: { refreshToken: { accessToken: 'new', refreshToken: 'refresh-2', expiresIn: 1800 } },
      }),
    )
    const tokens = await Promise.all([getAccessToken(), getAccessToken(), refreshAccessToken()])
    expect(tokens).toEqual(['new', 'new', 'new'])
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(refreshTokenStorage.get()).toBe('refresh-2')
  })

  it('reuses a valid access token without calling the server', async () => {
    useAuthStore.setState({ accessToken: 'fresh', expiresAt: Date.now() + 600_000 })
    expect(await getAccessToken()).toBe('fresh')
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('ends the session when the refresh token is rejected', async () => {
    fetchMock.mockImplementation(() =>
      respond({
        errors: [{ message: 'Invalid refresh token', extensions: { code: 'UNAUTHENTICATED' } }],
      }),
    )
    expect(await refreshAccessToken()).toBeNull()
    const state = useAuthStore.getState()
    expect(state.status).toBe('anonymous')
    expect(state.sessionExpired).toBe(true)
    expect(refreshTokenStorage.get()).toBeNull()
  })

  it('keeps retrying a session restore while the backend is unreachable', async () => {
    vi.useFakeTimers()
    try {
      useAuthStore.setState({ accessToken: null, expiresAt: 0, status: 'unknown' })
      let calls = 0
      fetchMock.mockImplementation(() => {
        calls += 1
        if (calls === 1) return Promise.reject(new TypeError('Failed to fetch'))
        if (calls === 2) {
          return respond({
            data: { refreshToken: { accessToken: 'a2', refreshToken: 'r2', expiresIn: 900 } },
          })
        }
        return respond({
          data: {
            me: {
              id: 'u1',
              email: 'a@example.com',
              fullName: null,
              isVerified: true,
              role: 'user',
              permissions: [],
            },
          },
        })
      })
      const restoring = restoreSession()
      await vi.advanceTimersByTimeAsync(0)
      expect(useAuthStore.getState().offline).toBe(true)
      expect(useAuthStore.getState().status).toBe('unknown')
      expect(refreshTokenStorage.get()).toBe('refresh-1')
      await vi.advanceTimersByTimeAsync(1000)
      await restoring
      const state = useAuthStore.getState()
      expect(state.status).toBe('authenticated')
      expect(state.offline).toBe(false)
      expect(refreshTokenStorage.get()).toBe('r2')
    } finally {
      vi.useRealTimers()
    }
  })

  it('signs out on restore when the refresh token is rejected', async () => {
    useAuthStore.setState({ accessToken: null, expiresAt: 0, status: 'unknown' })
    fetchMock.mockImplementation(() =>
      respond({ errors: [{ message: 'Invalid', extensions: { code: 'UNAUTHENTICATED' } }] }),
    )
    await restoreSession()
    expect(useAuthStore.getState().status).toBe('anonymous')
    expect(useAuthStore.getState().sessionExpired).toBe(true)
    expect(refreshTokenStorage.get()).toBeNull()
  })

  it('keeps the session on network errors', async () => {
    fetchMock.mockImplementation(() => Promise.reject(new TypeError('Failed to fetch')))
    expect(await refreshAccessToken()).toBeNull()
    expect(refreshTokenStorage.get()).toBe('refresh-1')
    expect(useAuthStore.getState().status).toBe('authenticated')
  })
})

describe('Google sign-in', () => {
  const fetchMock = vi.fn()
  beforeEach(() => {
    vi.stubGlobal('fetch', fetchMock)
    useAuthStore.setState({ accessToken: null, expiresAt: 0, status: 'anonymous', user: null })
    refreshTokenStorage.set(null)
  })
  afterEach(() => {
    vi.unstubAllGlobals()
    fetchMock.mockReset()
  })

  it("exchanges Google's ID token for this app's tokens and loads the account", async () => {
    fetchMock
      .mockImplementationOnce(() =>
        respond({
          data: {
            googleLogin: {
              accessToken: 'app-access',
              refreshToken: 'app-refresh',
              expiresIn: 900,
              isNewUser: true,
            },
          },
        }),
      )
      .mockImplementationOnce(() =>
        respond({
          data: {
            me: {
              id: 'u1',
              email: 'alice@gmail.com',
              fullName: 'Alice',
              isVerified: true,
              role: 'user',
              permissions: [],
            },
          },
        }),
      )
    const result = await signInWithGoogle('google-id-token')
    expect(result.isNewUser).toBe(true)
    expect(result.user.email).toBe('alice@gmail.com')
    const body = JSON.parse(String(fetchMock.mock.calls[0]?.[1]?.body)) as {
      variables: { idToken: string }
    }
    expect(body.variables.idToken).toBe('google-id-token')
    expect(useAuthStore.getState().accessToken).toBe('app-access')
    expect(refreshTokenStorage.get()).toBe('app-refresh')
    expect(useAuthStore.getState().status).toBe('authenticated')
  })

  it('surfaces the server message when the account needs linking', async () => {
    const message = 'An account with this email already exists.'
    fetchMock.mockImplementation(() =>
      respond({
        errors: [{ message, extensions: { code: 'CONFLICT', reason: 'ACCOUNT_LINKING_REQUIRED' } }],
      }),
    )
    await expect(signInWithGoogle('google-id-token')).rejects.toThrow(message)
    expect(useAuthStore.getState().accessToken).toBeNull()
  })
})
