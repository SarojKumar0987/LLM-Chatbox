import {
  Activity,
  ArrowLeft,
  BarChart3,
  Bell,
  Boxes,
  CreditCard,
  FileDown,
  KeyRound,
  LayoutDashboard,
  ListChecks,
  Menu,
  Receipt,
  RotateCcw,
  ScrollText,
  Server,
  Shield,
  Sparkles,
  Users,
} from 'lucide-react'
import { Suspense, type ComponentType } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'

import { ErrorBoundary } from '@/components/common/ErrorBoundary'
import { PageLoader } from '@/components/common/Loader'
import { ThemeToggle } from '@/components/common/ThemeToggle'
import { UserMenu } from '@/components/common/UserMenu'
import { Button } from '@/components/ui/button'
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from '@/components/ui/sheet'
import { PERMISSIONS, ROUTES } from '@/config/constants'
import { useAuthStore, hasPermission } from '@/stores/authStore'
import { cn } from '@/lib/utils'

interface NavItem {
  to: string
  label: string
  icon: ComponentType<{ className?: string }>
  permission: string
  end?: boolean
}

const ADMIN_NAV: NavItem[] = [
  {
    to: ROUTES.admin,
    label: 'Overview',
    icon: LayoutDashboard,
    permission: PERMISSIONS.dashboardRead,
    end: true,
  },
  {
    to: ROUTES.adminAnalytics,
    label: 'Analytics',
    icon: BarChart3,
    permission: PERMISSIONS.usageRead,
  },
  { to: ROUTES.adminUsers, label: 'Users', icon: Users, permission: PERMISSIONS.usersRead },
  { to: ROUTES.adminRoles, label: 'Roles', icon: Shield, permission: PERMISSIONS.rolesManage },
  {
    to: ROUTES.adminPermissions,
    label: 'Permissions',
    icon: KeyRound,
    permission: PERMISSIONS.rolesManage,
  },
  { to: ROUTES.adminProviders, label: 'LLM providers', icon: Server, permission: PERMISSIONS.all },
  { to: ROUTES.adminModels, label: 'LLM models', icon: Boxes, permission: PERMISSIONS.llmManage },
  { to: ROUTES.adminPlans, label: 'Plans', icon: Sparkles, permission: PERMISSIONS.plansManage },
  {
    to: ROUTES.adminSubscriptions,
    label: 'Subscriptions',
    icon: ListChecks,
    permission: PERMISSIONS.subscriptionsRead,
  },
  {
    to: ROUTES.adminPayments,
    label: 'Payments',
    icon: CreditCard,
    permission: PERMISSIONS.paymentsRead,
  },
  {
    to: ROUTES.adminRefunds,
    label: 'Refunds',
    icon: RotateCcw,
    permission: PERMISSIONS.paymentsRead,
  },
  {
    to: ROUTES.adminInvoices,
    label: 'Invoices',
    icon: Receipt,
    permission: PERMISSIONS.paymentsRead,
  },
  {
    to: ROUTES.adminNotifications,
    label: 'Notifications',
    icon: Bell,
    permission: PERMISSIONS.notificationsSend,
  },
  {
    to: ROUTES.adminReports,
    label: 'Reports',
    icon: FileDown,
    permission: PERMISSIONS.paymentsRead,
  },
  {
    to: ROUTES.adminAuditLogs,
    label: 'Audit & API logs',
    icon: ScrollText,
    permission: PERMISSIONS.logsRead,
  },
  {
    to: ROUTES.adminHealth,
    label: 'System health',
    icon: Activity,
    permission: PERMISSIONS.cacheManage,
  },
]

function AdminNav({ onNavigate }: { onNavigate?: () => void }) {
  const user = useAuthStore((s) => s.user)
  return (
    <nav className="flex flex-col gap-0.5 p-2" aria-label="Admin">
      {ADMIN_NAV.filter((item) => hasPermission(user, item.permission)).map(
        ({ to, label, icon: Icon, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            onClick={onNavigate}
            className={({ isActive }) =>
              cn(
                'flex items-center gap-2 rounded-md px-3 py-2 text-sm text-sidebar-foreground/80 hover:bg-sidebar-accent',
                isActive && 'bg-sidebar-accent font-medium text-sidebar-foreground',
              )
            }
          >
            <Icon className="size-4" /> {label}
          </NavLink>
        ),
      )}
    </nav>
  )
}

export function AdminLayout() {
  const location = useLocation()
  return (
    <div className="flex h-full">
      <aside className="hidden w-60 shrink-0 flex-col border-r bg-sidebar lg:flex">
        <div className="flex items-center gap-2 px-4 py-3 font-semibold">
          <Shield className="size-5" /> Admin
        </div>
        <div className="flex-1 overflow-y-auto">
          <AdminNav />
        </div>
        <div className="border-t p-2">
          <Button asChild variant="ghost" size="sm" className="w-full justify-start">
            <Link to={ROUTES.chat}>
              <ArrowLeft /> Back to chat
            </Link>
          </Button>
        </div>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center gap-2 border-b px-4 py-2">
          <Sheet>
            <SheetTrigger asChild>
              <Button
                variant="ghost"
                size="icon"
                className="lg:hidden"
                aria-label="Open admin menu"
              >
                <Menu />
              </Button>
            </SheetTrigger>
            <SheetContent side="left" className="w-64 bg-sidebar p-0">
              <SheetTitle className="px-4 pt-4">Admin</SheetTitle>
              <AdminNav />
            </SheetContent>
          </Sheet>
          <div className="flex-1" />
          <ThemeToggle />
          <UserMenu compact />
        </header>
        <main className="flex-1 overflow-y-auto px-4 py-6 lg:px-8">
          <ErrorBoundary resetKey={location.pathname}>
            <Suspense fallback={<PageLoader />}>
              <Outlet />
            </Suspense>
          </ErrorBoundary>
        </main>
      </div>
    </div>
  )
}
