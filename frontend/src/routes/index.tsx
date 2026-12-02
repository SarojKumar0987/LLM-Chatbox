import { lazy, Suspense, type ComponentType, type LazyExoticComponent } from 'react'
import { createBrowserRouter, Navigate, Outlet } from 'react-router-dom'

import { ErrorBoundary } from '@/components/common/ErrorBoundary'
import { PageLoader } from '@/components/common/Loader'
import { ADMIN_PERMISSIONS, PERMISSIONS, ROUTES } from '@/config/constants'
import { AdminLayout } from '@/layouts/AdminLayout'
import { AuthLayout } from '@/layouts/AuthLayout'
import { ChatLayout } from '@/layouts/ChatLayout'
import { DashboardLayout } from '@/layouts/DashboardLayout'
import { GuestRoute } from '@/routes/GuestRoute'
import { PermissionRoute } from '@/routes/PermissionRoute'
import { ProtectedRoute } from '@/routes/ProtectedRoute'

function named<M extends Record<string, unknown>, K extends keyof M>(
  load: () => Promise<M>,
  name: K,
): LazyExoticComponent<ComponentType> {
  return lazy(async () => ({ default: (await load())[name] as ComponentType }))
}

// Every page is its own chunk; the admin area is never downloaded by regular users.
const LoginPage = lazy(() => import('@/features/auth/pages/LoginPage'))
const RegisterPage = lazy(() => import('@/features/auth/pages/RegisterPage'))
const ForgotPasswordPage = lazy(() => import('@/features/auth/pages/ForgotPasswordPage'))
const ResetPasswordPage = lazy(() => import('@/features/auth/pages/ResetPasswordPage'))
const statusPages = () => import('@/features/auth/pages/StatusPages')
const UnauthorizedPage = named(statusPages, 'UnauthorizedPage')
const SessionExpiredPage = named(statusPages, 'SessionExpiredPage')
const VerifyEmailPage = named(statusPages, 'VerifyEmailPage')
const NotFoundPage = named(statusPages, 'NotFoundPage')

const ChatPage = lazy(() => import('@/features/chat/pages/ChatPage'))
const DocumentsPage = lazy(() => import('@/features/documents/pages/DocumentsPage'))
const PricingPage = lazy(() => import('@/features/subscriptions/pages/PricingPage'))
const SubscriptionPage = lazy(() => import('@/features/subscriptions/pages/SubscriptionPage'))
const UsagePage = lazy(() => import('@/features/usage/pages/UsagePage'))
const PaymentsPage = lazy(() => import('@/features/payments/pages/PaymentsPage'))
const paymentResults = () => import('@/features/payments/pages/PaymentResultPage')
const PaymentSuccessPage = named(paymentResults, 'PaymentSuccessPage')
const PaymentCancelledPage = named(paymentResults, 'PaymentCancelledPage')
const PaymentFailedPage = named(paymentResults, 'PaymentFailedPage')
const InvoicesPage = lazy(() => import('@/features/invoices/pages/InvoicesPage'))
const NotificationsPage = lazy(() => import('@/features/notifications/pages/NotificationsPage'))
const ArchivedPage = lazy(() => import('@/features/conversations/pages/ArchivedConversationsPage'))
const ProfilePage = lazy(() => import('@/features/profile/pages/ProfilePage'))
const SettingsPage = lazy(() => import('@/features/settings/pages/SettingsPage'))

const AdminDashboardPage = lazy(() => import('@/features/admin/dashboard/AdminDashboardPage'))
const SystemHealthPage = lazy(() => import('@/features/admin/dashboard/SystemHealthPage'))
const AnalyticsPage = lazy(() => import('@/features/admin/analytics/AnalyticsPage'))
const UsersPage = lazy(() => import('@/features/admin/users/UsersPage'))
const RolesPage = lazy(() => import('@/features/admin/roles/RolesPage'))
const PermissionsPage = lazy(() => import('@/features/admin/permissions/PermissionsPage'))
const ProvidersPage = lazy(() => import('@/features/admin/providers/ProvidersPage'))
const ModelsPage = lazy(() => import('@/features/admin/models/ModelsPage'))
const PlansPage = lazy(() => import('@/features/admin/plans/PlansPage'))
const AdminSubscriptionsPage = lazy(
  () => import('@/features/admin/subscriptions/AdminSubscriptionsPage'),
)
const AdminPaymentsPage = lazy(() => import('@/features/admin/payments/AdminPaymentsPage'))
const AdminInvoicesPage = lazy(() => import('@/features/admin/payments/AdminInvoicesPage'))
const RefundsPage = lazy(() => import('@/features/admin/refunds/RefundsPage'))
const AdminNotificationsPage = lazy(
  () => import('@/features/admin/notifications/AdminNotificationsPage'),
)
const ReportsPage = lazy(() => import('@/features/admin/reports/ReportsPage'))
const AuditLogsPage = lazy(() => import('@/features/admin/audit-logs/AuditLogsPage'))

function Page() {
  return (
    <ErrorBoundary>
      <Suspense fallback={<PageLoader />}>
        <Outlet />
      </Suspense>
    </ErrorBoundary>
  )
}

function guarded(permission: string, element: React.ReactNode) {
  return <PermissionRoute anyOf={[permission]}>{element}</PermissionRoute>
}

export const routes = [
  {
    element: <Page />,
    children: [
      { path: ROUTES.home, element: <Navigate to={ROUTES.chat} replace /> },
      {
        element: <GuestRoute />,
        children: [
          {
            element: <AuthLayout />,
            children: [
              { path: ROUTES.login, element: <LoginPage /> },
              { path: ROUTES.register, element: <RegisterPage /> },
              { path: ROUTES.forgotPassword, element: <ForgotPasswordPage /> },
              { path: ROUTES.resetPassword, element: <ResetPasswordPage /> },
            ],
          },
        ],
      },
      {
        element: <AuthLayout />,
        // Public: the emailed link may open in a tab without a session.
        children: [
          { path: ROUTES.sessionExpired, element: <SessionExpiredPage /> },
          { path: ROUTES.verifyEmail, element: <VerifyEmailPage /> },
        ],
      },
      { path: ROUTES.unauthorized, element: <UnauthorizedPage /> },
      {
        element: <ProtectedRoute />,
        children: [
          {
            element: <ChatLayout />,
            children: [
              { path: ROUTES.chat, element: <ChatPage /> },
              { path: '/chat/:conversationId', element: <ChatPage /> },
            ],
          },
          {
            element: <DashboardLayout />,
            children: [
              { path: ROUTES.documents, element: <DocumentsPage /> },
              { path: ROUTES.pricing, element: <PricingPage /> },
              { path: ROUTES.subscription, element: <SubscriptionPage /> },
              { path: ROUTES.usage, element: <UsagePage /> },
              { path: ROUTES.payments, element: <PaymentsPage /> },
              { path: ROUTES.invoices, element: <InvoicesPage /> },
              { path: ROUTES.notifications, element: <NotificationsPage /> },
              { path: ROUTES.archived, element: <ArchivedPage /> },
              { path: ROUTES.profile, element: <ProfilePage /> },
              { path: ROUTES.settings, element: <SettingsPage /> },
              { path: ROUTES.billingSuccess, element: <PaymentSuccessPage /> },
              { path: ROUTES.billingCancel, element: <PaymentCancelledPage /> },
              { path: ROUTES.billingFailed, element: <PaymentFailedPage /> },
            ],
          },
          {
            element: <PermissionRoute anyOf={ADMIN_PERMISSIONS} />,
            children: [
              {
                element: <AdminLayout />,
                children: [
                  {
                    path: ROUTES.admin,
                    element: guarded(PERMISSIONS.dashboardRead, <AdminDashboardPage />),
                  },
                  {
                    path: ROUTES.adminAnalytics,
                    element: guarded(PERMISSIONS.usageRead, <AnalyticsPage />),
                  },
                  {
                    path: ROUTES.adminUsers,
                    element: guarded(PERMISSIONS.usersRead, <UsersPage />),
                  },
                  {
                    path: ROUTES.adminRoles,
                    element: guarded(PERMISSIONS.rolesManage, <RolesPage />),
                  },
                  {
                    path: ROUTES.adminPermissions,
                    element: guarded(PERMISSIONS.rolesManage, <PermissionsPage />),
                  },
                  {
                    path: ROUTES.adminProviders,
                    element: guarded(PERMISSIONS.all, <ProvidersPage />),
                  },
                  {
                    path: ROUTES.adminModels,
                    element: guarded(PERMISSIONS.llmManage, <ModelsPage />),
                  },
                  {
                    path: ROUTES.adminPlans,
                    element: guarded(PERMISSIONS.plansManage, <PlansPage />),
                  },
                  {
                    path: ROUTES.adminSubscriptions,
                    element: guarded(PERMISSIONS.subscriptionsRead, <AdminSubscriptionsPage />),
                  },
                  {
                    path: ROUTES.adminPayments,
                    element: guarded(PERMISSIONS.paymentsRead, <AdminPaymentsPage />),
                  },
                  {
                    path: ROUTES.adminRefunds,
                    element: guarded(PERMISSIONS.paymentsRead, <RefundsPage />),
                  },
                  {
                    path: ROUTES.adminInvoices,
                    element: guarded(PERMISSIONS.paymentsRead, <AdminInvoicesPage />),
                  },
                  {
                    path: ROUTES.adminNotifications,
                    element: guarded(PERMISSIONS.notificationsSend, <AdminNotificationsPage />),
                  },
                  {
                    path: ROUTES.adminReports,
                    element: guarded(PERMISSIONS.paymentsRead, <ReportsPage />),
                  },
                  {
                    path: ROUTES.adminAuditLogs,
                    element: guarded(PERMISSIONS.logsRead, <AuditLogsPage />),
                  },
                  {
                    path: ROUTES.adminHealth,
                    element: guarded(PERMISSIONS.cacheManage, <SystemHealthPage />),
                  },
                ],
              },
            ],
          },
        ],
      },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
]

export function createRouter() {
  return createBrowserRouter(routes)
}
