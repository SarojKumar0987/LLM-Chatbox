import { Navigate, Outlet, useLocation } from 'react-router-dom'

import { SessionLoader } from '@/components/common/Loader'
import { ROUTES } from '@/config/constants'
import { useNotificationStream } from '@/features/notifications/hooks/useNotificationStream'
import { useAuthStore } from '@/stores/authStore'

/** Signed-in users only; others go to login (or "session expired") and come back after.
 * Also keeps the live notification stream open while signed in. */
export function ProtectedRoute() {
  const status = useAuthStore((s) => s.status)
  const expired = useAuthStore((s) => s.sessionExpired)
  const userId = useAuthStore((s) => s.user?.id ?? null)
  const location = useLocation()
  useNotificationStream(status === 'authenticated' ? userId : null)
  if (status === 'unknown') return <SessionLoader />
  if (status === 'anonymous') {
    return (
      <Navigate
        to={expired ? ROUTES.sessionExpired : ROUTES.login}
        replace
        state={{ from: location.pathname + location.search }}
      />
    )
  }
  return <Outlet />
}
