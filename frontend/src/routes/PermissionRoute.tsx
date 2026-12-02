import type { ReactNode } from 'react'
import { Navigate, Outlet } from 'react-router-dom'

import { ROUTES } from '@/config/constants'
import { useAnyPermission } from '@/hooks/usePermission'
import { useAuthStore } from '@/stores/authStore'

export function PermissionRoute({
  anyOf,
  role,
  children,
}: {
  anyOf?: readonly string[]
  role?: string
  children?: ReactNode
}) {
  const allowedByPermission = useAnyPermission(anyOf ?? [])
  const userRole = useAuthStore((s) => s.user?.role)
  const allowed = (anyOf ? allowedByPermission : true) && (role ? userRole === role : true)
  if (!allowed) return <Navigate to={ROUTES.unauthorized} replace />
  return children ?? <Outlet />
}
