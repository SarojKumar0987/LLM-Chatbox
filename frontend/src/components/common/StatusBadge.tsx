import { Badge } from '@/components/ui/badge'
import { cn } from '@/lib/utils'
import { humanize } from '@/utils/format'

const TONES: Record<string, string> = {
  good: 'border-success/40 bg-success/10 text-success',
  warn: 'border-warning/40 bg-warning/10 text-warning-foreground dark:text-warning',
  bad: 'border-destructive/40 bg-destructive/10 text-destructive',
  neutral: '',
}

const STATUS_TONE: Record<string, keyof typeof TONES> = {
  ACTIVE: 'good',
  READY: 'good',
  SUCCESS: 'good',
  PROCESSED: 'good',
  PAID: 'good',
  ISSUED: 'good',
  COMPLETED: 'good',
  PENDING: 'warn',
  PROCESSING: 'warn',
  UPLOADING: 'warn',
  STREAMING: 'warn',
  PAST_DUE: 'warn',
  PARTIALLY_REFUNDED: 'warn',
  FAILED: 'bad',
  QUARANTINED: 'bad',
  CANCELLED: 'neutral',
  EXPIRED: 'neutral',
  REFUNDED: 'neutral',
  VOID: 'neutral',
}

export function StatusBadge({ status, className }: { status: string; className?: string }) {
  const tone = STATUS_TONE[status] ?? 'neutral'
  return (
    <Badge variant="outline" className={cn(TONES[tone], className)}>
      {humanize(status)}
    </Badge>
  )
}
