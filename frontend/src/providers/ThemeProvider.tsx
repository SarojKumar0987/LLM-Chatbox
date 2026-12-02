import { useEffect, type ReactNode } from 'react'

import { useTheme } from '@/hooks/useTheme'

export function ThemeProvider({ children }: { children: ReactNode }) {
  const { resolved } = useTheme()
  useEffect(() => {
    const root = document.documentElement
    root.classList.toggle('dark', resolved === 'dark')
    root.style.colorScheme = resolved
  }, [resolved])
  return children
}
