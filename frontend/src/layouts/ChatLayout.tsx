import { Suspense } from 'react'
import { Outlet, useLocation } from 'react-router-dom'

import { ErrorBoundary } from '@/components/common/ErrorBoundary'
import { PageLoader } from '@/components/common/Loader'
import { Sheet, SheetContent, SheetTitle } from '@/components/ui/sheet'
import { ChatSidebar } from '@/features/chat/components/ChatSidebar'
import { cn } from '@/lib/utils'
import { useUiStore } from '@/stores/uiStore'

export function ChatLayout() {
  const location = useLocation()
  const collapsed = useUiStore((s) => s.sidebarCollapsed)
  const mobileOpen = useUiStore((s) => s.mobileSidebarOpen)
  const setMobileOpen = useUiStore((s) => s.setMobileSidebarOpen)
  return (
    <div className="flex h-full">
      <aside
        className={cn(
          'hidden shrink-0 border-r transition-[width] duration-200 lg:block',
          collapsed ? 'w-0 overflow-hidden border-r-0' : 'w-72',
        )}
        aria-hidden={collapsed}
      >
        {collapsed ? null : <ChatSidebar />}
      </aside>
      <Sheet open={mobileOpen} onOpenChange={setMobileOpen}>
        <SheetContent side="left" className="w-80 max-w-[85vw] p-0">
          <SheetTitle className="sr-only">Conversations</SheetTitle>
          <ChatSidebar onNavigate={() => setMobileOpen(false)} />
        </SheetContent>
      </Sheet>
      <main className="flex min-w-0 flex-1 flex-col">
        <ErrorBoundary resetKey={location.pathname}>
          <Suspense fallback={<PageLoader />}>
            <Outlet />
          </Suspense>
        </ErrorBoundary>
      </main>
    </div>
  )
}
