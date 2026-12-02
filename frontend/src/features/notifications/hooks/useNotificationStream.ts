import { useApolloClient } from '@apollo/client/react'
import { print, type DocumentNode } from 'graphql'
import { createClient, type Client } from 'graphql-ws'
import { useEffect } from 'react'
import { toast } from 'sonner'

import { env } from '@/config/env'
import type { NotificationReceivedSubscription as Result } from '@/graphql/generated/graphql'
import {
  EntitlementsQuery,
  InvoicesQuery,
  NotificationsQuery,
  PaymentsQuery,
  RemainingLimitsQuery,
  SubscriptionHistoryQuery,
  SubscriptionOverviewQuery,
  UnreadCountQuery,
} from '@/graphql/queries'
import { getAccessToken } from '@/graphql/session'
import { NotificationReceivedSubscription } from '@/graphql/subscriptions'

type Notification = Result['notificationReceived']

const QUERY = print(NotificationReceivedSubscription)
const MAX_SEEN = 500
const MAX_BACKOFF_MS = 30_000

const BILLING_TYPES = /^(payment|refund|renewal|subscription|auto_renew)/

/** Live notifications for the signed-in user.
 *
 * Uses its own WebSocket (not Apollo's shared one): this subscription stays open for the
 * whole session, while the server authenticates a socket once, at connect. Keeping chat
 * streams on Apollo's lazy socket means they always connect with a fresh token. The server
 * completes this stream when its token expires; we reconnect with a fresh token and resume
 * from the newest createdAt received, so nothing is missed or shown twice. */
export function useNotificationStream(userId: string | null): void {
  const client = useApolloClient()

  useEffect(() => {
    if (!userId) return
    let disposed = false
    let since: string | null = null
    let failures = 0
    let ws: Client | null = null
    let timer: ReturnType<typeof setTimeout> | undefined
    const seen = new Set<string>()

    const receive = (n: Notification) => {
      if (seen.has(n.id)) return
      seen.add(n.id)
      if (seen.size > MAX_SEEN) seen.delete(seen.values().next().value as string)
      if (!since || n.createdAt > since) since = n.createdAt

      if (!n.readAt) {
        client.cache.updateQuery({ query: UnreadCountQuery }, (data) =>
          data
            ? {
                ...data,
                notifications: { ...data.notifications, total: data.notifications.total + 1 },
              }
            : data,
        )
      }
      const include: DocumentNode[] = [NotificationsQuery]
      if (BILLING_TYPES.test(n.type)) {
        include.push(
          SubscriptionOverviewQuery,
          SubscriptionHistoryQuery,
          PaymentsQuery,
          InvoicesQuery,
          EntitlementsQuery,
          RemainingLimitsQuery,
        )
      }
      void client.refetchQueries({ include }).catch(() => undefined)
      toast(n.title, { id: `notification-${n.id}`, description: n.body ?? undefined })
    }

    const reconnect = (delay: number) => {
      void ws?.dispose()
      ws = null
      if (disposed) return
      timer = setTimeout(connect, delay)
    }

    function connect() {
      if (disposed) return
      ws = createClient({
        url: env.graphqlWsUrl,
        connectionParams: async () => {
          const token = await getAccessToken()
          return token ? { Authorization: `Bearer ${token}` } : {}
        },
        retryAttempts: 0,
      })
      ws.subscribe<Result>(
        { query: QUERY, variables: { since } },
        {
          next: ({ data }) => {
            failures = 0
            if (data) receive(data.notificationReceived)
          },
          // Token expiry: reconnect right away with a fresh token.
          complete: () => reconnect(250),
          error: () => {
            failures += 1
            const backoff = Math.min(1000 * 2 ** failures, MAX_BACKOFF_MS)
            reconnect(backoff + Math.random() * 500)
          },
        },
      )
      void client.refetchQueries({ include: [UnreadCountQuery] }).catch(() => undefined)
    }

    connect()
    return () => {
      disposed = true
      clearTimeout(timer)
      void ws?.dispose()
    }
  }, [client, userId])
}
