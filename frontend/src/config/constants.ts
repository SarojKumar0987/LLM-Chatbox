export const ROUTES = {
  home: '/',
  login: '/login',
  register: '/register',
  verifyEmail: '/verify-email',
  forgotPassword: '/forgot-password',
  resetPassword: '/reset-password',
  unauthorized: '/unauthorized',
  sessionExpired: '/session-expired',

  chat: '/chat',
  chatConversation: (id: string) => `/chat/${id}`,

  documents: '/documents',
  pricing: '/pricing',
  subscription: '/account/subscription',
  usage: '/account/usage',
  payments: '/account/payments',
  invoices: '/account/invoices',
  notifications: '/account/notifications',
  archived: '/account/archived',
  profile: '/account/profile',
  settings: '/account/settings',
  billingSuccess: '/billing/success',
  billingCancel: '/billing/cancel',
  billingFailed: '/billing/failed',

  admin: '/admin',
  adminUsers: '/admin/users',
  adminRoles: '/admin/roles',
  adminPermissions: '/admin/permissions',
  adminProviders: '/admin/providers',
  adminModels: '/admin/models',
  adminPlans: '/admin/plans',
  adminSubscriptions: '/admin/subscriptions',
  adminPayments: '/admin/payments',
  adminRefunds: '/admin/refunds',
  adminInvoices: '/admin/invoices',
  adminAnalytics: '/admin/analytics',
  adminNotifications: '/admin/notifications',
  adminReports: '/admin/reports',
  adminAuditLogs: '/admin/audit-logs',
  adminHealth: '/admin/health',
} as const

export const PERMISSIONS = {
  all: '*',
  usersRead: 'users:read',
  usersWrite: 'users:write',
  rolesManage: 'roles:manage',
  llmManage: 'llm:manage',
  plansManage: 'plans:manage',
  subscriptionsRead: 'subscriptions:read',
  subscriptionsWrite: 'subscriptions:write',
  paymentsRead: 'payments:read',
  paymentsRefund: 'payments:refund',
  usageRead: 'usage:read',
  logsRead: 'logs:read',
  cacheManage: 'cache:manage',
  dashboardRead: 'dashboard:read',
  notificationsSend: 'notifications:send',
} as const

export type Permission = (typeof PERMISSIONS)[keyof typeof PERMISSIONS]

export const ADMIN_PERMISSIONS: Permission[] = [
  PERMISSIONS.dashboardRead,
  PERMISSIONS.usersRead,
  PERMISSIONS.paymentsRead,
  PERMISSIONS.subscriptionsRead,
  PERMISSIONS.logsRead,
  PERMISSIONS.llmManage,
  PERMISSIONS.plansManage,
  PERMISSIONS.rolesManage,
]

export const DOCUMENT_TYPES: Record<string, string[]> = {
  'application/pdf': ['.pdf'],
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document': ['.docx'],
  'text/plain': ['.txt'],
  'text/csv': ['.csv'],
  'text/markdown': ['.md', '.markdown'],
}
export const DOCUMENT_EXTENSIONS = Object.values(DOCUMENT_TYPES).flat()
export const MAX_UPLOAD_MB = 50

export const PAGE_SIZE = 20
export const SEARCH_DEBOUNCE_MS = 300
export const STORAGE_KEYS = {
  refreshToken: 'llmchat.session',
  theme: 'llmchat.theme',
  ui: 'llmchat.ui',
  chat: 'llmchat.chat',
} as const
