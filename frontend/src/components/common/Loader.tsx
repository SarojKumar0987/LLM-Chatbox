import { Loader2 } from 'lucide-react'

import { Skeleton } from '@/components/ui/skeleton'
import { cn } from '@/lib/utils'
import { useAuthStore } from '@/stores/authStore'

export function Spinner({ className, label = 'Loading' }: { className?: string; label?: string }) {
  return (
    <Loader2 className={cn('size-4 animate-spin', className)} aria-label={label} role="status" />
  )
}

export function PageLoader({ message }: { message?: string }) {
  return (
    <div
      className="flex h-full min-h-40 flex-col items-center justify-center gap-3"
      aria-busy="true"
    >
      <Spinner className="size-6 text-muted-foreground" />
      {message && <p className="text-sm text-muted-foreground">{message}</p>}
    </div>
  )
}

export function SessionLoader() {
  const offline = useAuthStore((s) => s.offline)
  return <PageLoader message={offline ? "Can't reach the server. Retrying…" : undefined} />
}

export function ListSkeleton({ rows = 5, className }: { rows?: number; className?: string }) {
  return (
    <div className={cn('space-y-2', className)} aria-busy="true" aria-label="Loading">
      {Array.from({ length: rows }, (_, i) => (
        <Skeleton key={i} className="h-10 w-full" />
      ))}
    </div>
  )
}

export function CardSkeleton({ count = 4 }: { count?: number }) {
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4" aria-busy="true">
      {Array.from({ length: count }, (_, i) => (
        <Skeleton key={i} className="h-28 w-full rounded-xl" />
      ))}
    </div>
  )
}
