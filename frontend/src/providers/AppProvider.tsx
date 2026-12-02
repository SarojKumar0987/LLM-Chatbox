import { ApolloProvider } from '@apollo/client/react'
import { useEffect, type ReactNode } from 'react'
import { Toaster } from 'sonner'

import { TooltipProvider } from '@/components/ui/tooltip'
import { apolloClient } from '@/graphql/client'
import { restoreSession, syncCurrentUser } from '@/graphql/session'
import { useTheme } from '@/hooks/useTheme'
import { ThemeProvider } from '@/providers/ThemeProvider'

function ThemedToaster() {
  const { resolved } = useTheme()
  return <Toaster theme={resolved} richColors closeButton position="top-right" />
}

export function AppProvider({ children }: { children: ReactNode }) {
  useEffect(() => {
    void restoreSession()
    // Pick up role/permission changes made while the tab was in the background.
    const onVisible = () => {
      if (document.visibilityState === 'visible') syncCurrentUser()
    }
    document.addEventListener('visibilitychange', onVisible)
    return () => document.removeEventListener('visibilitychange', onVisible)
  }, [])
  return (
    <ApolloProvider client={apolloClient}>
      <ThemeProvider>
        <TooltipProvider delayDuration={300}>
          {children}
          <ThemedToaster />
        </TooltipProvider>
      </ThemeProvider>
    </ApolloProvider>
  )
}
