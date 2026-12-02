import { useState } from 'react'
import { RouterProvider } from 'react-router-dom'

import { ErrorBoundary } from '@/components/common/ErrorBoundary'
import { AppProvider } from '@/providers/AppProvider'
import { createRouter } from '@/routes'

export default function App() {
  const [router] = useState(createRouter)
  return (
    <ErrorBoundary>
      <AppProvider>
        <RouterProvider router={router} />
      </AppProvider>
    </ErrorBoundary>
  )
}
