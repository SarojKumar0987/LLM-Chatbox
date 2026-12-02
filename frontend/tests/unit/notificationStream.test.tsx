import { ApolloClient, ApolloLink, InMemoryCache, Observable } from '@apollo/client'
import { ApolloProvider } from '@apollo/client/react'
import { act, renderHook } from '@testing-library/react'
import type { ReactNode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { useNotificationStream } from '@/features/notifications/hooks/useNotificationStream'
import { UnreadCountQuery } from '@/graphql/queries'

interface Sink {
  next: (value: { data?: unknown }) => void
  error: (e: unknown) => void
  complete: () => void
}
const sockets: { variables: Record<string, unknown>; sink: Sink; disposed: boolean }[] = []

vi.mock('graphql-ws', () => ({
  createClient: () => {
    const socket = { variables: {}, sink: null as unknown as Sink, disposed: false }
    return {
      subscribe: (payload: { variables: Record<string, unknown> }, sink: Sink) => {
        socket.variables = payload.variables
        socket.sink = sink
        sockets.push(socket)
        return () => undefined
      },
      dispose: () => {
        socket.disposed = true
      },
    }
  },
}))
vi.mock('@/graphql/session', () => ({ getAccessToken: async () => 'token' }))
const toast = vi.hoisted(() => vi.fn())
vi.mock('sonner', () => ({ toast }))

function notification(id: string, createdAt: string) {
  return {
    data: {
      notificationReceived: {
        __typename: 'Notification',
        id,
        type: 'payment_succeeded',
        title: `title ${id}`,
        body: null,
        readAt: null,
        createdAt,
      },
    },
  }
}

describe('useNotificationStream', () => {
  let client: ApolloClient

  beforeEach(() => {
    vi.useFakeTimers()
    sockets.length = 0
    toast.mockClear()
    client = new ApolloClient({
      cache: new InMemoryCache(),
      link: new ApolloLink(() => new Observable((o) => o.complete())),
    })
    client.cache.writeQuery({
      query: UnreadCountQuery,
      data: { notifications: { __typename: 'NotificationPage', total: 2 } },
    })
  })
  afterEach(() => vi.useRealTimers())

  const wrapper = ({ children }: { children: ReactNode }) => (
    <ApolloProvider client={client}>{children}</ApolloProvider>
  )
  const unread = () => client.cache.readQuery({ query: UnreadCountQuery })?.notifications.total

  it('does nothing while signed out', () => {
    renderHook(() => useNotificationStream(null), { wrapper })
    expect(sockets).toHaveLength(0)
  })

  it('counts and toasts each notification once, then resumes from the newest after the stream ends', () => {
    const { unmount } = renderHook(() => useNotificationStream('user-1'), { wrapper })
    expect(sockets).toHaveLength(1)
    expect(sockets[0]!.variables).toEqual({ since: null })

    act(() => {
      sockets[0]!.sink.next(notification('a', '2026-12-01T10:00:00+00:00'))
      sockets[0]!.sink.next(notification('a', '2026-12-01T10:00:00+00:00'))
      sockets[0]!.sink.next(notification('b', '2026-12-01T10:00:05+00:00'))
    })
    expect(unread()).toBe(4)
    expect(toast).toHaveBeenCalledTimes(2)

    act(() => sockets[0]!.sink.complete())
    expect(sockets[0]!.disposed).toBe(true)
    act(() => void vi.advanceTimersByTime(300))
    expect(sockets).toHaveLength(2)
    expect(sockets[1]!.variables).toEqual({ since: '2026-12-01T10:00:05+00:00' })

    act(() => sockets[1]!.sink.next(notification('b', '2026-12-01T10:00:05+00:00')))
    expect(unread()).toBe(4)

    unmount()
    expect(sockets[1]!.disposed).toBe(true)
  })

  it('backs off after errors instead of reconnecting immediately', () => {
    renderHook(() => useNotificationStream('user-1'), { wrapper })
    act(() => sockets[0]!.sink.error(new Error('network')))
    act(() => void vi.advanceTimersByTime(1000))
    expect(sockets).toHaveLength(1)
    act(() => void vi.advanceTimersByTime(2000))
    expect(sockets).toHaveLength(2)
  })
})
