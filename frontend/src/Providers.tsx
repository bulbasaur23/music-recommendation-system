import { type QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { ServerAwakeProvider } from '@/api/ServerAwakeProvider'
import { queryClient } from '@/queryClient'
import { ThemeProvider } from '@/theme/ThemeProvider'

/** Everything the app needs around it except the router (tests bring their own). */
export function Providers({ client = queryClient, children }: { client?: QueryClient; children: ReactNode }) {
  return (
    <QueryClientProvider client={client}>
      <ServerAwakeProvider>
        <ThemeProvider>{children}</ThemeProvider>
      </ServerAwakeProvider>
    </QueryClientProvider>
  )
}
