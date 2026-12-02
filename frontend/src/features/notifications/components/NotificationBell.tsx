import { useQuery } from '@apollo/client/react'
import { Bell } from 'lucide-react'
import { Link } from 'react-router-dom'

import { Button } from '@/components/ui/Button'
import { ROUTES } from '@/config/constants'
import { UnreadCountQuery } from '@/graphql/queries'

export function NotificationBell() {
  const { data } = useQuery(UnreadCountQuery)
  const unread = data?.notifications.total ?? 0
  return (
    <Button asChild variant="ghost" size="icon" className="relative">
      <Link
        to={ROUTES.notifications}
        aria-label={unread ? `Notifications, ${unread} unread` : 'Notifications'}
      >
        <Bell />
        {unread ? (
          <span className="absolute top-1 right-1 flex min-w-4 items-center justify-center rounded-full bg-destructive px-1 text-[10px] leading-4 font-medium text-white">
            {unread > 99 ? '99+' : unread}
          </span>
        ) : null}
      </Link>
    </Button>
  )
}
