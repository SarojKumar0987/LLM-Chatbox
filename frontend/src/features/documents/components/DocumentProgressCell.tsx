import { useSubscription } from '@apollo/client/react'

import { StatusBadge } from '@/components/common/StatusBadge'
import { Progress } from '@/components/ui/progress'
import type { DocumentStatus } from '@/graphql/generated/graphql'
import { DocumentsQuery } from '@/graphql/queries'
import { DocumentProgressSubscription } from '@/graphql/subscriptions'
import { humanize } from '@/utils/format'

const ACTIVE: DocumentStatus[] = ['UPLOADING', 'PENDING', 'PROCESSING']

export function DocumentProgressCell({
  id,
  status,
  stage,
  progress,
  errorMessage,
}: {
  id: string
  status: DocumentStatus
  stage: string
  progress: number
  errorMessage?: string | null
}) {
  const active = ACTIVE.includes(status)
  const { data } = useSubscription(DocumentProgressSubscription, {
    variables: { documentId: id },
    skip: !active,
    onData: ({ client, data: next }) => {
      const s = next.data?.documentProgress.status
      if (s && !ACTIVE.includes(s)) void client.refetchQueries({ include: [DocumentsQuery] })
    },
  })
  const live = data?.documentProgress
  const current = live?.status ?? status
  const percent = live?.progress ?? progress
  return (
    <div className="min-w-32 space-y-1">
      <StatusBadge status={current} />
      {ACTIVE.includes(current) ? (
        <>
          <Progress value={percent} className="h-1.5" aria-label={`Processing ${percent}%`} />
          <p className="text-xs text-muted-foreground">
            {humanize(live?.stage ?? stage)} · {percent}%
          </p>
        </>
      ) : null}
      {current === 'FAILED' || current === 'QUARANTINED' ? (
        <p className="max-w-56 text-xs text-destructive">{live?.errorMessage ?? errorMessage}</p>
      ) : null}
    </div>
  )
}
