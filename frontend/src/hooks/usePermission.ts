import { hasPermission, useAuthStore } from '@/stores/authStore'

export function useAnyPermission(permissions: readonly string[]): boolean {
  return useAuthStore((s) => permissions.some((p) => hasPermission(s.user, p)))
}

export function useIsSuperAdmin(): boolean {
  return useAuthStore((s) => s.user?.permissions.includes('*') ?? false)
}
