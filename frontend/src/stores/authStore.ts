import { create } from 'zustand'

import { STORAGE_KEYS } from '@/config/constants'

export interface SessionUser {
  id: string
  email: string
  fullName: string | null
  isVerified: boolean
  role: string | null
  permissions: string[]
}

export type AuthStatus = 'unknown' | 'authenticated' | 'anonymous'

interface AuthState {
  accessToken: string | null
  expiresAt: number
  user: SessionUser | null
  status: AuthStatus
  sessionExpired: boolean
  offline: boolean
  setTokens: (accessToken: string, refreshToken: string, expiresInSeconds: number) => void
  setUser: (user: SessionUser | null) => void
  setOffline: (offline: boolean) => void
  markAnonymous: (expired?: boolean) => void
}

/** The backend returns refresh tokens in the response body (no HttpOnly cookie support),
 * so the token is kept in sessionStorage: it survives a reload but not the tab, and each
 * tab has its own (refresh tokens are single-use with reuse detection, so tabs must not
 * share one). Access tokens never leave memory. */
export const refreshTokenStorage = {
  get(): string | null {
    try {
      return sessionStorage.getItem(STORAGE_KEYS.refreshToken)
    } catch {
      return null
    }
  },
  set(token: string | null): void {
    try {
      if (token) sessionStorage.setItem(STORAGE_KEYS.refreshToken, token)
      else sessionStorage.removeItem(STORAGE_KEYS.refreshToken)
    } catch {
      /* storage unavailable: the session lasts until reload */
    }
  },
}

export const useAuthStore = create<AuthState>()((set) => ({
  accessToken: null,
  expiresAt: 0,
  user: null,
  status: 'unknown',
  sessionExpired: false,
  offline: false,
  setTokens: (accessToken, refreshToken, expiresInSeconds) => {
    refreshTokenStorage.set(refreshToken)
    set({ accessToken, expiresAt: Date.now() + expiresInSeconds * 1000, sessionExpired: false })
  },
  setUser: (user) => set({ user, status: user ? 'authenticated' : 'anonymous', offline: false }),
  setOffline: (offline) => set({ offline }),
  markAnonymous: (expired = false) => {
    refreshTokenStorage.set(null)
    set({
      accessToken: null,
      expiresAt: 0,
      user: null,
      status: 'anonymous',
      sessionExpired: expired,
      offline: false,
    })
  },
}))

export function hasPermission(user: SessionUser | null, permission: string): boolean {
  if (!user) return false
  return user.permissions.includes('*') || user.permissions.includes(permission)
}
