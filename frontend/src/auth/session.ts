import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiError, api, setCsrfToken } from '@/lib/api'
import type { SessionInfo } from '@/lib/types'

export const SESSION_KEY = ['session'] as const

/** The current session, or null when signed out. Network failures surface as query errors. */
async function fetchSession(): Promise<SessionInfo | null> {
  try {
    const session = await api<SessionInfo>('/auth/me')
    setCsrfToken(session.csrf_token)
    return session
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      setCsrfToken(null)
      return null
    }
    throw error
  }
}

export function useSession() {
  return useQuery({ queryKey: SESSION_KEY, queryFn: fetchSession, staleTime: 60_000, retry: false })
}

export function useLogin() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (credentials: { username: string; password: string }) =>
      api<SessionInfo>('/auth/login', { method: 'POST', body: credentials }),
    onSuccess: (session) => {
      setCsrfToken(session.csrf_token)
      queryClient.setQueryData(SESSION_KEY, session)
    },
  })
}

export function useLogout() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => api<void>('/auth/logout', { method: 'POST' }),
    onSettled: () => {
      // Even if the call failed the user asked to leave: drop local state and cached data.
      setCsrfToken(null)
      queryClient.clear()
      queryClient.setQueryData(SESSION_KEY, null)
    },
  })
}

/** True when the signed-in user holds `permission` (the server still enforces it). */
export function can(session: SessionInfo | null | undefined, permission: string): boolean {
  return !!session && session.permissions.includes(permission)
}
