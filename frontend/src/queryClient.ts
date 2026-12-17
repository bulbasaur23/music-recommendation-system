import { QueryClient } from '@tanstack/react-query'

/** The app's one request cache (tests make their own). */
export const queryClient = new QueryClient({
  defaultOptions: { queries: { refetchOnWindowFocus: false } },
})
