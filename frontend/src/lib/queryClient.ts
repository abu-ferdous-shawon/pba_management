import { QueryClient } from '@tanstack/react-query'
import { ApiError } from '@/lib/api'

/**
 * Reads retry briefly on network blips. Mutations never auto-retry here: money-changing calls
 * are retried only deliberately, with an idempotency key, so a retry cannot double-charge.
 */
export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 5_000,
        refetchOnWindowFocus: true,
        retry: (count, error) => error instanceof ApiError && error.isNetwork && count < 2,
      },
      mutations: { retry: false },
    },
  })
}
