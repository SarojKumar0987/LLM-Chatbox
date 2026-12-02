/** Access-token lifecycle: one shared refresh at a time (concurrent requests wait for the
 * same promise), proactive refresh shortly before expiry, and sign-out on failure. Uses
 * fetch directly (not Apollo) so a refresh never goes through the auth links. */
import { print } from 'graphql'

import { env } from '@/config/env'
import { MeQuery } from '@/graphql/queries'
import { GoogleLoginMutation, LoginMutation, RefreshTokenMutation } from '@/graphql/mutations'
import type { LoginMutationVariables, MeQuery as MeResult } from '@/graphql/generated/graphql'
import { refreshTokenStorage, useAuthStore, type SessionUser } from '@/stores/authStore'

const REFRESH_MARGIN_MS = 30_000
const REQUEST_TIMEOUT_MS = 30_000

/** fetch with a time limit, still honouring the caller's own abort signal (Apollo aborts
 * requests whose queries are unsubscribed). A timeout rejects with a TimeoutError. */
export const fetchWithTimeout: typeof fetch = (input, init = {}) => {
  const timeout = AbortSignal.timeout(REQUEST_TIMEOUT_MS)
  const signal = init.signal ? AbortSignal.any([init.signal, timeout]) : timeout
  return fetch(input, { ...init, signal })
}

interface GraphQLResponse<T> {
  data?: T | null
  errors?: { message: string; extensions?: { code?: string } }[]
}

export class GraphQLRequestError extends Error {
  readonly code: string | undefined

  constructor(message: string, code?: string) {
    super(message)
    this.name = 'GraphQLRequestError'
    this.code = code
  }
}

export async function rawGraphQL<T>(
  query: string,
  variables: Record<string, unknown>,
  accessToken?: string | null,
): Promise<T> {
  const response = await fetchWithTimeout(env.graphqlUrl, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
    },
    body: JSON.stringify({ query, variables }),
  })
  let body: GraphQLResponse<T>
  try {
    body = (await response.json()) as GraphQLResponse<T>
  } catch {
    throw new GraphQLRequestError(`Server error (${response.status})`, 'NETWORK_ERROR')
  }
  const error = body.errors?.[0]
  if (error) throw new GraphQLRequestError(error.message, error.extensions?.code)
  if (!body.data) throw new GraphQLRequestError('Empty response', 'NETWORK_ERROR')
  return body.data
}

interface TokenPair {
  accessToken: string
  refreshToken: string
  expiresIn: number
}

function storeTokens(pair: TokenPair): string {
  useAuthStore.getState().setTokens(pair.accessToken, pair.refreshToken, pair.expiresIn)
  return pair.accessToken
}

let inflight: Promise<string | null> | null = null

/** Exchanges the stored refresh token for a new pair. Concurrent callers share one
 * request (refresh tokens are single-use). Resolves null when the session is gone. */
export function refreshAccessToken(): Promise<string | null> {
  if (!inflight) {
    inflight = (async () => {
      const refreshToken = refreshTokenStorage.get()
      if (!refreshToken) return null
      try {
        const data = await rawGraphQL<{ refreshToken: TokenPair }>(print(RefreshTokenMutation), {
          input: { refreshToken },
        })
        return storeTokens(data.refreshToken)
      } catch (error) {
        // Network trouble keeps the session (the next request retries); a rejected
        // token ends it.
        if (error instanceof GraphQLRequestError && error.code !== 'NETWORK_ERROR') {
          useAuthStore.getState().markAnonymous(true)
        }
        return null
      }
    })().finally(() => {
      inflight = null
    })
  }
  return inflight
}

export async function getAccessToken(): Promise<string | null> {
  const { accessToken, expiresAt } = useAuthStore.getState()
  if (accessToken && expiresAt - Date.now() > REFRESH_MARGIN_MS) return accessToken
  if (!refreshTokenStorage.get()) return accessToken
  return refreshAccessToken()
}

function toSessionUser(me: MeResult['me']): SessionUser {
  return {
    id: me.id,
    email: me.email,
    fullName: me.fullName ?? null,
    isVerified: me.isVerified,
    role: me.role ?? null,
    permissions: me.permissions,
  }
}

export async function loadCurrentUser(): Promise<SessionUser | null> {
  const token = await getAccessToken()
  if (!token) return null
  const data = await rawGraphQL<MeResult>(print(MeQuery), {}, token)
  const user = toSessionUser(data.me)
  useAuthStore.getState().setUser(user)
  return user
}

/** Transport failures (offline, timeout, backend restarting), as opposed to a GraphQL
 * error from a server that answered. */
export function isNetworkFailure(error: unknown): boolean {
  if (error instanceof GraphQLRequestError) return error.code === 'NETWORK_ERROR'
  return (
    error instanceof TypeError || (error instanceof DOMException && error.name === 'TimeoutError')
  )
}

const RESTORE_RETRY_MAX_MS = 15_000

/** On app start: restore the session from the refresh token, if any. While the backend
 * can't be reached the refresh token is kept and the attempt repeats with backoff, so a
 * reload during a backend restart doesn't sign the user out. */
export async function restoreSession(): Promise<void> {
  for (let attempt = 0; ; attempt++) {
    const store = useAuthStore.getState()
    if (!refreshTokenStorage.get()) {
      // Never signed in, or the refresh token was rejected (which also sets sessionExpired).
      store.markAnonymous(store.sessionExpired)
      return
    }
    try {
      // A null user with the refresh token still stored means the refresh couldn't reach
      // the server (a rejected token is removed), so it counts as a network failure.
      if (await loadCurrentUser()) {
        store.setOffline(false)
        return
      }
    } catch (error) {
      if (!isNetworkFailure(error)) {
        store.markAnonymous(false)
        return
      }
    }
    if (!refreshTokenStorage.get()) continue
    store.setOffline(true)
    const delay = Math.min(1000 * 2 ** attempt, RESTORE_RETRY_MAX_MS)
    await new Promise((resolve) => setTimeout(resolve, delay))
  }
}

const USER_SYNC_INTERVAL_MS = 15_000
let lastUserSync = 0

/** Reloads the signed-in user's role and permissions (throttled), so the navigation follows
 * changes an admin made. Called on FORBIDDEN errors and when the tab regains focus; the
 * backend stays the authority for every operation. */
export function syncCurrentUser(): void {
  if (useAuthStore.getState().status !== 'authenticated') return
  if (Date.now() - lastUserSync < USER_SYNC_INTERVAL_MS) return
  lastUserSync = Date.now()
  loadCurrentUser().catch(() => undefined)
}

export async function signIn(input: LoginMutationVariables['input']): Promise<SessionUser> {
  const data = await rawGraphQL<{ login: TokenPair }>(print(LoginMutation), { input })
  storeTokens(data.login)
  const user = await loadCurrentUser()
  if (!user) throw new GraphQLRequestError('Could not load your account')
  return user
}

/** Signs in (or signs up) with a Google ID token from Google Identity Services. The
 * backend verifies the token and returns this app's own tokens; Google's is discarded. */
export async function signInWithGoogle(
  idToken: string,
): Promise<{ user: SessionUser; isNewUser: boolean }> {
  const data = await rawGraphQL<{ googleLogin: TokenPair & { isNewUser: boolean } }>(
    print(GoogleLoginMutation),
    { idToken },
  )
  storeTokens(data.googleLogin)
  const user = await loadCurrentUser()
  if (!user) throw new GraphQLRequestError('Could not load your account')
  return { user, isNewUser: data.googleLogin.isNewUser }
}
