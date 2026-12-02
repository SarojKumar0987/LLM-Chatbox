import {
  Archive,
  BarChart3,
  Bell,
  CreditCard,
  FileText,
  LogOut,
  Receipt,
  Settings,
  Shield,
  Sparkles,
  User,
} from 'lucide-react'
import { Link } from 'react-router-dom'

import { Avatar, AvatarFallback } from '@/components/ui/avatar'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { ADMIN_PERMISSIONS, ROUTES } from '@/config/constants'
import { useAuth } from '@/hooks/useAuth'
import { useAnyPermission } from '@/hooks/usePermission'
import { cn } from '@/lib/utils'
import { initials } from '@/utils/format'

export function UserMenu({ compact = false }: { compact?: boolean }) {
  const { user, logout } = useAuth()
  const isAdmin = useAnyPermission(ADMIN_PERMISSIONS)
  if (!user) return null
  const links = [
    { to: ROUTES.profile, label: 'Profile', icon: User },
    { to: ROUTES.subscription, label: 'Subscription', icon: Sparkles },
    { to: ROUTES.usage, label: 'Usage', icon: BarChart3 },
    { to: ROUTES.documents, label: 'Documents', icon: FileText },
    { to: ROUTES.payments, label: 'Payments', icon: CreditCard },
    { to: ROUTES.invoices, label: 'Invoices', icon: Receipt },
    { to: ROUTES.notifications, label: 'Notifications', icon: Bell },
    { to: ROUTES.archived, label: 'Archived chats', icon: Archive },
    { to: ROUTES.settings, label: 'Settings', icon: Settings },
  ]
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button
          variant="ghost"
          className={cn('h-auto w-full justify-start gap-2 px-2 py-1.5', compact && 'w-auto')}
          aria-label="Account menu"
        >
          <Avatar className="size-7">
            <AvatarFallback className="text-xs">
              {initials(user.fullName, user.email)}
            </AvatarFallback>
          </Avatar>
          {compact ? null : (
            <span className="min-w-0 flex-1 truncate text-left text-sm">
              {user.fullName || user.email}
            </span>
          )}
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-56">
        <DropdownMenuLabel className="font-normal">
          <p className="truncate text-sm font-medium">{user.fullName || 'Account'}</p>
          <p className="truncate text-xs text-muted-foreground">{user.email}</p>
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        {links.map(({ to, label, icon: Icon }) => (
          <DropdownMenuItem key={to} asChild>
            <Link to={to}>
              <Icon /> {label}
            </Link>
          </DropdownMenuItem>
        ))}
        {isAdmin ? (
          <>
            <DropdownMenuSeparator />
            <DropdownMenuItem asChild>
              <Link to={ROUTES.admin}>
                <Shield /> Admin
              </Link>
            </DropdownMenuItem>
          </>
        ) : null}
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={() => void logout()}>
          <LogOut /> Sign out
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
