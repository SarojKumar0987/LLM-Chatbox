import { Outlet } from 'react-router-dom'

import { ThemeToggle } from '@/components/common/ThemeToggle'
import { env } from '@/config/env'

export function AuthLayout() {
  return (
    <div className="flex min-h-full flex-col">
      <header className="flex items-center justify-between px-4 py-3 sm:px-6">
        <div className="flex items-center gap-2 font-semibold">
          <img src="/logo.svg" alt="" className="size-7" />
          {env.appName}
        </div>
        <ThemeToggle />
      </header>
      <main className="flex flex-1 items-center justify-center px-4 py-8">
        <div className="w-full max-w-sm">
          <Outlet />
        </div>
      </main>
    </div>
  )
}
