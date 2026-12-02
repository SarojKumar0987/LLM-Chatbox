import { Navigate, Outlet } from 'react-router-dom'

import { SessionLoader } from '@/components/common/Loader'
import { ROUTES } from '@/config/constants'
import { useAuthStore } from '@/stores/authStore'

export function GuestRoute() {
  const status = useAuthStore((s) => s.status)
  if (status === 'unknown') return <SessionLoader />
  if (status === 'authenticated') return <Navigate to={ROUTES.chat} replace />
  return <Outlet />
}
