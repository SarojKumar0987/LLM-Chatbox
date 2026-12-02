import { useQuery } from '@apollo/client/react'
import { differenceInCalendarDays, parseISO } from 'date-fns'
import { MessageSquare, PanelLeftClose, Search, SquarePen } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'

import { ErrorState } from '@/components/common/EmptyState'
import { ListSkeleton } from '@/components/common/Loader'
import { UserMenu } from '@/components/common/UserMenu'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { ROUTES } from '@/config/constants'
import { env } from '@/config/env'
import { ConversationItem } from '@/features/chat/components/ConversationItem'
import type { ConversationFieldsFragment } from '@/graphql/generated/graphql'
import { ConversationsQuery } from '@/graphql/queries'
import { useDebounce } from '@/hooks/useDebounce'
import { useUiStore } from '@/stores/uiStore'

const PAGE = 40

const GROUPS = [
  'Pinned',
  'Today',
  'Yesterday',
  'Previous 7 days',
  'Previous 30 days',
  'Older',
] as const

function groupOf(c: ConversationFieldsFragment, now: Date): (typeof GROUPS)[number] {
  if (c.isPinned) return 'Pinned'
  const days = differenceInCalendarDays(now, parseISO(c.lastMessageAt ?? c.createdAt))
  if (days <= 0) return 'Today'
  if (days === 1) return 'Yesterday'
  if (days < 7) return 'Previous 7 days'
  if (days < 30) return 'Previous 30 days'
  return 'Older'
}

export function ChatSidebar({ onNavigate }: { onNavigate?: () => void }) {
  const [search, setSearch] = useState('')
  const [limit, setLimit] = useState(PAGE)
  const q = useDebounce(search.trim())
  const toggleSidebar = useUiStore((s) => s.toggleSidebar)
  const { data, loading, error, refetch } = useQuery(ConversationsQuery, {
    variables: { q: q || null, archived: false, offset: 0, limit },
  })
  const items = useMemo(() => data?.conversations.items ?? [], [data])
  const grouped = useMemo(() => {
    const now = new Date()
    const map = new Map<string, ConversationFieldsFragment[]>()
    for (const c of items) {
      const group = groupOf(c, now)
      map.set(group, [...(map.get(group) ?? []), c])
    }
    return GROUPS.filter((g) => map.has(g)).map((g) => ({ group: g, items: map.get(g) ?? [] }))
  }, [items])

  return (
    <div className="flex h-full flex-col bg-sidebar text-sidebar-foreground">
      <div className="flex items-center gap-1 px-2 py-2">
        <Link
          to={ROUTES.chat}
          onClick={onNavigate}
          className="flex items-center gap-2 px-2 font-semibold"
        >
          <img src="/logo.svg" alt="" className="size-6" />
          <span className="truncate">{env.appName}</span>
        </Link>
        <div className="flex-1" />
        <Button
          variant="ghost"
          size="icon"
          className="hidden lg:inline-flex"
          onClick={toggleSidebar}
          aria-label="Hide sidebar"
        >
          <PanelLeftClose />
        </Button>
      </div>
      <div className="space-y-2 px-2">
        <Button asChild variant="outline" className="w-full justify-start">
          <Link to={ROUTES.chat} onClick={onNavigate}>
            <SquarePen /> New chat
          </Link>
        </Button>
        <div className="relative">
          <Search className="pointer-events-none absolute top-2.5 left-2.5 size-4 text-muted-foreground" />
          <Input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search chats"
            aria-label="Search conversations"
            className="bg-background pl-8"
          />
        </div>
      </div>
      <nav className="mt-2 flex-1 overflow-y-auto px-2 pb-2" aria-label="Conversations">
        {error && !items.length ? (
          <ErrorState error={error} onRetry={() => void refetch()} className="mt-2 p-4" />
        ) : loading && !items.length ? (
          <ListSkeleton rows={8} className="mt-2" />
        ) : !items.length ? (
          <div className="mt-6 flex flex-col items-center gap-2 px-4 text-center text-sm text-muted-foreground">
            <MessageSquare className="size-5" />
            {q ? 'No conversations match.' : 'Your conversations will appear here.'}
          </div>
        ) : (
          <>
            {grouped.map(({ group, items: groupItems }) => (
              <section key={group} className="mt-3" aria-label={group}>
                <h2 className="px-3 pb-1 text-xs font-medium text-muted-foreground">{group}</h2>
                <ul className="space-y-0.5">
                  {groupItems.map((c) => (
                    <ConversationItem key={c.id} conversation={c} onNavigate={onNavigate} />
                  ))}
                </ul>
              </section>
            ))}
            {data?.conversations.hasMore ? (
              <Button
                variant="ghost"
                size="sm"
                className="mt-2 w-full"
                disabled={loading}
                onClick={() => setLimit((l) => Math.min(l + PAGE, 100))}
              >
                Load more
              </Button>
            ) : null}
          </>
        )}
      </nav>
      <div className="border-t p-2">
        <UserMenu />
      </div>
    </div>
  )
}
