import { ArrowLeft } from 'lucide-react'
import { Suspense } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'

import { ErrorBoundary } from '@/components/common/ErrorBoundary'
import { PageLoader } from '@/components/common/Loader'
import { NotificationBell } from '@/features/notifications/components/NotificationBell'
import { ThemeToggle } from '@/components/common/ThemeToggle'
import { UserMenu } from '@/components/common/UserMenu'
import { Button } from '@/components/ui/button'
import { ROUTES } from '@/config/constants'
import { cn } from '@/lib/utils'

const NAV = [
  { to: ROUTES.profile, label: 'Profile' },
  { to: ROUTES.settings, label: 'Settings' },
  { to: ROUTES.subscription, label: 'Subscription' },
  { to: ROUTES.usage, label: 'Usage' },
  { to: ROUTES.documents, label: 'Documents' },
  { to: ROUTES.payments, label: 'Payments' },
  { to: ROUTES.invoices, label: 'Invoices' },
  { to: ROUTES.notifications, label: 'Notifications' },
  { to: ROUTES.archived, label: 'Archived' },
]

export function DashboardLayout() {
  const location = useLocation()
  return (
    <div className="flex min-h-full flex-col">
      <header className="sticky top-0 z-20 border-b bg-background/95 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center gap-2 px-4 py-2">
          <Button asChild variant="ghost" size="sm">
            <Link to={ROUTES.chat}>
              <ArrowLeft /> Chat
            </Link>
          </Button>
          <div className="flex-1" />
          <NotificationBell />
          <ThemeToggle />
          <UserMenu compact />
        </div>
        <nav
          className="mx-auto flex max-w-6xl gap-1 overflow-x-auto px-4 pb-2 text-sm"
          aria-label="Account"
        >
          {NAV.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              className={({ isActive }) =>
                cn(
                  'rounded-md px-3 py-1.5 whitespace-nowrap text-muted-foreground hover:bg-accent hover:text-foreground',
                  isActive && 'bg-accent font-medium text-foreground',
                )
              }
            >
              {item.label}
            </NavLink>
          ))}
        </nav>
      </header>
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6">
        <ErrorBoundary resetKey={location.pathname}>
          <Suspense fallback={<PageLoader />}>
            <Outlet />
          </Suspense>
        </ErrorBoundary>
      </main>
    </div>
  )
}
