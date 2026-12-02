import type { ReactNode } from 'react'

import { useAnyPermission } from '@/hooks/usePermission'

/** Renders children only for users holding one of the permissions. UI only: the backend
 * enforces authorization on every operation. */
export function Can({
  permission,
  children,
  fallback = null,
}: {
  permission: string | readonly string[]
  children: ReactNode
  fallback?: ReactNode
}) {
  const allowed = useAnyPermission(typeof permission === 'string' ? [permission] : permission)
  return allowed ? children : fallback
}
