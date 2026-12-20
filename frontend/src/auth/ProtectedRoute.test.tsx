import { screen } from '@testing-library/react'
import { Route, Routes } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import { ProtectedRoute } from '@/auth/ProtectedRoute'
import { CASHIER_SESSION, mockApi, renderWithProviders, unauthenticated } from '@/test/utils'

function renderGuarded(permission?: string) {
  return renderWithProviders(
    <Routes>
      <Route path="/login" element={<p>LOGIN PAGE</p>} />
      <Route element={<ProtectedRoute permission={permission} />}>
        <Route path="/" element={<p>SECRET AREA</p>} />
      </Route>
    </Routes>,
  )
}

describe('ProtectedRoute', () => {
  it('sends anonymous visitors to the login page', async () => {
    mockApi({ 'GET /auth/me': unauthenticated })
    renderGuarded()
    expect(await screen.findByText('LOGIN PAGE')).toBeInTheDocument()
    expect(screen.queryByText('SECRET AREA')).not.toBeInTheDocument()
  })

  it('shows a loading status while the session is being checked', () => {
    mockApi({ 'GET /auth/me': () => ({ body: CASHIER_SESSION }) })
    renderGuarded()
    expect(screen.getByRole('status', { name: 'Loading…' })).toBeInTheDocument()
  })

  it('lets a signed-in user in', async () => {
    mockApi({ 'GET /auth/me': () => ({ body: CASHIER_SESSION }) })
    renderGuarded()
    expect(await screen.findByText('SECRET AREA')).toBeInTheDocument()
  })

  it('shows "no access" when the role lacks the permission', async () => {
    mockApi({ 'GET /auth/me': () => ({ body: CASHIER_SESSION }) })
    renderGuarded('users.manage')
    expect(await screen.findByText('You do not have access to this page')).toBeInTheDocument()
    expect(screen.queryByText('SECRET AREA')).not.toBeInTheDocument()
  })

  it('offers a retry instead of a blank page when the server is unreachable', async () => {
    mockApi({
      'GET /auth/me': () => {
        throw new TypeError('Failed to fetch')
      },
    })
    renderGuarded()
    expect(await screen.findByRole('alert')).toHaveTextContent('cannot reach the server')
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })
})
