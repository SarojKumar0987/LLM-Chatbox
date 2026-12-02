import { useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { print } from 'graphql'

import { ROUTES } from '@/config/constants'
import { clearPrivateData } from '@/graphql/client'
import { LogoutMutation } from '@/graphql/mutations'
import { rawGraphQL, signIn, signInWithGoogle } from '@/graphql/session'
import type { LoginMutationVariables } from '@/graphql/generated/graphql'
import { refreshTokenStorage, useAuthStore } from '@/stores/authStore'

export function useAuth() {
  const user = useAuthStore((s) => s.user)
  const status = useAuthStore((s) => s.status)
  const navigate = useNavigate()

  const login = useCallback(async (input: LoginMutationVariables['input']) => {
    await clearPrivateData()
    return signIn(input)
  }, [])

  const loginWithGoogle = useCallback(async (idToken: string) => {
    await clearPrivateData()
    return signInWithGoogle(idToken)
  }, [])

  const logout = useCallback(async () => {
    const refreshToken = refreshTokenStorage.get()
    const accessToken = useAuthStore.getState().accessToken
    if (refreshToken) {
      try {
        await rawGraphQL(print(LogoutMutation), { input: { refreshToken } }, accessToken)
      } catch {
        /* the local session ends regardless */
      }
    }
    useAuthStore.getState().markAnonymous(false)
    await clearPrivateData()
    navigate(ROUTES.login, { replace: true })
  }, [navigate])

  return {
    user,
    status,
    isAuthenticated: status === 'authenticated',
    login,
    loginWithGoogle,
    logout,
  }
}
