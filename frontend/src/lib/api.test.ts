import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, api, setCsrfToken } from '@/lib/api'

function stubFetch(status: number, body?: unknown) {
  const spy = vi.fn(
    async () => new Response(body === undefined ? null : JSON.stringify(body), { status }),
  )
  vi.stubGlobal('fetch', spy)
  return spy
}

afterEach(() => {
  setCsrfToken(null)
  vi.unstubAllGlobals()
})

describe('api', () => {
  it('sends the CSRF token on state-changing requests only', async () => {
    setCsrfToken('token-123')
    const spy = stubFetch(200, {})
    await api('/things')
    await api('/things', { method: 'POST', body: { a: 1 } })
    const [getInit, postInit] = spy.mock.calls.map((c) => (c as unknown[])[1] as RequestInit)
    expect((getInit?.headers as Record<string, string>)['X-CSRF-Token']).toBeUndefined()
    expect((postInit?.headers as Record<string, string>)['X-CSRF-Token']).toBe('token-123')
    expect(postInit?.credentials).toBe('same-origin')
  })

  it('returns undefined for 204 responses', async () => {
    stubFetch(204)
    await expect(api('/auth/logout', { method: 'POST' })).resolves.toBeUndefined()
  })

  it('turns the server error format into a typed ApiError', async () => {
    stubFetch(422, {
      error: {
        code: 'validation_error',
        message: 'Some details are missing or not valid.',
        details: [{ field: 'body.username', message: 'Field required' }],
        request_id: 'req-1',
      },
    })
    const error = await api('/users', { method: 'POST', body: {} }).catch((e: unknown) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({
      status: 422,
      code: 'validation_error',
      requestId: 'req-1',
      message: 'Some details are missing or not valid.',
    })
    expect((error as ApiError).details[0]?.field).toBe('body.username')
  })

  it('survives a non-JSON error body without leaking it', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => new Response('<html>Bad gateway: stack trace…</html>', { status: 502 })),
    )
    const error = (await api('/x').catch((e: unknown) => e)) as ApiError
    expect(error.status).toBe(502)
    expect(error.code).toBe('http_502')
    expect(error.message).not.toContain('stack trace')
  })

  it('reports an unreachable server as a network error', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
    const error = (await api('/x').catch((e: unknown) => e)) as ApiError
    expect(error.isNetwork).toBe(true)
    expect(error.status).toBe(0)
  })
})
