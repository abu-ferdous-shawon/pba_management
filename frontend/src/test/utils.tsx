import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, type RenderResult } from '@testing-library/react'
import type { ReactElement } from 'react'
import { MemoryRouter } from 'react-router-dom'
import { vi } from 'vitest'
import { setCsrfToken } from '@/lib/api'
import type { SessionInfo } from '@/lib/types'

export const CASHIER_SESSION: SessionInfo = {
  user: {
    id: '11111111-1111-4111-8111-111111111111',
    username: 'cashier1',
    full_name: 'Rahim Uddin',
    role: 'cashier',
    is_active: true,
    totp_enabled: false,
    version: 1,
    created_at: '2026-12-01T00:00:00Z',
  },
  csrf_token: 'a'.repeat(64),
  permissions: ['sessions.operate', 'customers.read'],
}

export function renderWithProviders(ui: ReactElement, route = '/'): RenderResult {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[route]}>{ui}</MemoryRouter>
    </QueryClientProvider>,
  )
}

type Handler = (init: RequestInit | undefined) => { status?: number; body?: unknown }

/** Replace global fetch with route handlers keyed "METHOD /path" (path without /api/v1). */
export function mockApi(handlers: Record<string, Handler>) {
  setCsrfToken(null)
  const spy = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input).replace('/api/v1', '')
    const key = `${init?.method ?? 'GET'} ${url}`
    const handler = handlers[key]
    if (!handler) throw new Error(`Unmocked request: ${key}`)
    const { status = 200, body } = handler(init)
    return new Response(body === undefined ? null : JSON.stringify(body), { status })
  })
  vi.stubGlobal('fetch', spy)
  return spy
}

export const unauthenticated: Handler = () => ({
  status: 401,
  body: { error: { code: 'unauthenticated', message: 'Please sign in to continue.' } },
})
