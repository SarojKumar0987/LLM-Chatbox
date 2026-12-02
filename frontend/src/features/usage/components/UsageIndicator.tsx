import { useQuery } from '@apollo/client/react'
import { Gauge } from 'lucide-react'
import { Link } from 'react-router-dom'

import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { ROUTES } from '@/config/constants'
import { RemainingLimitsQuery } from '@/graphql/queries'
import { cn } from '@/lib/utils'
import { formatCompact, formatDateTime, limitText } from '@/utils/format'

export function UsageIndicator({ className }: { className?: string }) {
  const { data } = useQuery(RemainingLimitsQuery)
  const r = data?.remainingLimits
  if (!r) return null
  const low =
    r.messagesLeftToday !== null && r.messagesLeftToday !== undefined && r.messagesLeftToday <= 5
  const label =
    r.messagesLeftToday !== null && r.messagesLeftToday !== undefined
      ? `${r.messagesLeftToday} messages left today`
      : r.tokensLeftToday !== null && r.tokensLeftToday !== undefined
        ? `${formatCompact(r.tokensLeftToday)} tokens left today`
        : 'Unlimited messages'
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Link
          to={ROUTES.usage}
          className={cn(
            'inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs text-muted-foreground hover:bg-accent',
            low && 'text-destructive',
            className,
          )}
        >
          <Gauge className="size-3.5" /> {label}
        </Link>
      </TooltipTrigger>
      <TooltipContent className="space-y-0.5 text-xs">
        <p>Messages today: {limitText(r.messagesLeftToday)} left</p>
        <p>Tokens today: {limitText(r.tokensLeftToday)} left</p>
        <p>Tokens this period: {limitText(r.tokensLeftThisPeriod)} left</p>
        <p>Resets {formatDateTime(r.resetsAt)}</p>
      </TooltipContent>
    </Tooltip>
  )
}
