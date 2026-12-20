import { act, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { axe } from 'jest-axe'
import { Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it } from 'vitest'
import { AppShell } from '@/components/layout/AppShell'
import { setLanguage } from '@/i18n'
import { HomePage } from '@/pages/HomePage'
import { CASHIER_SESSION, mockApi, renderWithProviders } from '@/test/utils'

function renderShell() {
  return renderWithProviders(
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<HomePage />} />
      </Route>
      <Route path="/login" element={<p>LOGIN PAGE</p>} />
    </Routes>,
  )
}

beforeEach(() => {
  setLanguage('en')
})

describe('AppShell', () => {
  it('greets the signed-in user with their role and has no a11y violations', async () => {
    mockApi({ 'GET /auth/me': () => ({ body: CASHIER_SESSION }) })
    const { container } = renderShell()
    expect(await screen.findByRole('heading', { name: 'Welcome, Rahim Uddin' })).toBeVisible()
    expect(screen.getByText('Signed in as Cashier')).toBeVisible()
    expect(await axe(container)).toHaveNoViolations()
  })

  it('switches the whole interface to Bangla and back', async () => {
    mockApi({ 'GET /auth/me': () => ({ body: CASHIER_SESSION }) })
    renderShell()
    await screen.findByRole('heading', { name: 'Welcome, Rahim Uddin' })
    await userEvent.click(screen.getByRole('button', { name: 'বাংলা' }))
    expect(await screen.findByRole('heading', { name: 'স্বাগতম, Rahim Uddin' })).toBeVisible()
    expect(screen.getByText('ক্যাশিয়ার হিসেবে সাইন ইন করা আছে')).toBeVisible()
    expect(document.documentElement.lang).toBe('bn')
    expect(localStorage.getItem('pba.language')).toBe('bn')
    await userEvent.click(screen.getByRole('button', { name: 'EN' }))
    expect(await screen.findByRole('heading', { name: 'Welcome, Rahim Uddin' })).toBeVisible()
  })

  it('marks the active language with aria-pressed (not colour alone)', async () => {
    mockApi({ 'GET /auth/me': () => ({ body: CASHIER_SESSION }) })
    renderShell()
    await screen.findByRole('heading', { name: /Welcome/ })
    expect(screen.getByRole('button', { name: 'EN' })).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByRole('button', { name: 'বাংলা' })).toHaveAttribute('aria-pressed', 'false')
  })

  it('toggles dark mode and remembers it', async () => {
    mockApi({ 'GET /auth/me': () => ({ body: CASHIER_SESSION }) })
    renderShell()
    await userEvent.click(await screen.findByRole('button', { name: 'Dark mode' }))
    expect(document.documentElement).toHaveClass('dark')
    expect(localStorage.getItem('pba.theme')).toBe('dark')
    await userEvent.click(screen.getByRole('button', { name: 'Light mode' }))
    expect(document.documentElement).not.toHaveClass('dark')
  })

  it('shows a clear alert when the connection is lost and announces recovery', async () => {
    mockApi({ 'GET /auth/me': () => ({ body: CASHIER_SESSION }) })
    renderShell()
    await screen.findByRole('heading', { name: /Welcome/ })
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()

    act(() => {
      window.dispatchEvent(new Event('offline'))
    })
    expect(await screen.findByRole('alert')).toHaveTextContent('Connection lost')

    act(() => {
      window.dispatchEvent(new Event('online'))
    })
    expect(await screen.findByRole('status')).toHaveTextContent('Back online')
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('signs out through the API with the CSRF token and returns to login', async () => {
    const spy = mockApi({
      'GET /auth/me': () => ({ body: CASHIER_SESSION }),
      'POST /auth/logout': () => ({ status: 204 }),
    })
    renderShell()
    await userEvent.click(await screen.findByRole('button', { name: 'Sign out' }))
    expect(await screen.findByText('LOGIN PAGE')).toBeInTheDocument()
    const logout = spy.mock.calls.find(([url]) => String(url).endsWith('/auth/logout'))
    const headers = logout?.[1]?.headers as Record<string, string>
    expect(headers['X-CSRF-Token']).toBe(CASHIER_SESSION.csrf_token)
  })
})
