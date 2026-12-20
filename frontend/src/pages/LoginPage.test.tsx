import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { axe } from 'jest-axe'
import { Route, Routes } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import { LoginPage } from '@/pages/LoginPage'
import { CASHIER_SESSION, mockApi, renderWithProviders, unauthenticated } from '@/test/utils'

function renderLogin() {
  return renderWithProviders(
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/" element={<p>HOME PAGE</p>} />
    </Routes>,
    '/login',
  )
}

describe('LoginPage', () => {
  it('has labelled fields and no accessibility violations', async () => {
    mockApi({ 'GET /auth/me': unauthenticated })
    const { container } = renderLogin()
    expect(await screen.findByLabelText('Username')).toBeInTheDocument()
    expect(screen.getByLabelText('Password')).toHaveAttribute('type', 'password')
    expect(await axe(container)).toHaveNoViolations()
  })

  it('keeps the button disabled until both fields are filled', async () => {
    mockApi({ 'GET /auth/me': unauthenticated })
    renderLogin()
    const submit = await screen.findByRole('button', { name: 'Sign in' })
    expect(submit).toBeDisabled()
    await userEvent.type(screen.getByLabelText('Username'), 'cashier1')
    expect(submit).toBeDisabled()
    await userEvent.type(screen.getByLabelText('Password'), 'Correct-Horse-9')
    expect(submit).toBeEnabled()
  })

  it('signs in and goes to the home page', async () => {
    const spy = mockApi({
      'GET /auth/me': unauthenticated,
      'POST /auth/login': () => ({ body: CASHIER_SESSION }),
    })
    renderLogin()
    await userEvent.type(await screen.findByLabelText('Username'), '  cashier1 ')
    await userEvent.type(screen.getByLabelText('Password'), 'Correct-Horse-9')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByText('HOME PAGE')).toBeInTheDocument()
    const loginCall = spy.mock.calls.find(([url]) => String(url).endsWith('/auth/login'))
    expect(JSON.parse(String(loginCall?.[1]?.body))).toEqual({
      username: 'cashier1',
      password: 'Correct-Horse-9',
    })
  })

  it('shows the server message in an alert when sign-in fails', async () => {
    mockApi({
      'GET /auth/me': unauthenticated,
      'POST /auth/login': () => ({
        status: 401,
        body: { error: { code: 'invalid_credentials', message: 'Wrong username or password.' } },
      }),
    })
    renderLogin()
    await userEvent.type(await screen.findByLabelText('Username'), 'cashier1')
    await userEvent.type(screen.getByLabelText('Password'), 'wrong-password')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Wrong username or password.')
    expect(screen.getByLabelText('Username')).toHaveAttribute('aria-describedby')
  })

  it('shows how long to wait when the account is temporarily locked', async () => {
    mockApi({
      'GET /auth/me': unauthenticated,
      'POST /auth/login': () => ({
        status: 429,
        body: {
          error: {
            code: 'login_locked',
            message: 'Too many wrong attempts. Please wait 30 seconds and try again.',
          },
        },
      }),
    })
    renderLogin()
    await userEvent.type(await screen.findByLabelText('Username'), 'cashier1')
    await userEvent.type(screen.getByLabelText('Password'), 'whatever-1')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('wait 30 seconds')
  })

  it('shows a friendly message, not a stack trace, when the server is unreachable', async () => {
    const spy = mockApi({ 'GET /auth/me': unauthenticated })
    renderLogin()
    await userEvent.type(await screen.findByLabelText('Username'), 'cashier1')
    await userEvent.type(screen.getByLabelText('Password'), 'whatever-1')
    spy.mockImplementation(async (input) => {
      if (String(input).endsWith('/auth/login')) throw new TypeError('Failed to fetch')
      return new Response(null, { status: 401 })
    })
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('cannot reach the server')
  })

  it('can reveal and hide the password', async () => {
    mockApi({ 'GET /auth/me': unauthenticated })
    renderLogin()
    const password = await screen.findByLabelText('Password')
    await userEvent.click(screen.getByRole('button', { name: 'Show password' }))
    expect(password).toHaveAttribute('type', 'text')
    await userEvent.click(screen.getByRole('button', { name: 'Hide password' }))
    expect(password).toHaveAttribute('type', 'password')
  })

  it('redirects away when already signed in', async () => {
    mockApi({ 'GET /auth/me': () => ({ body: CASHIER_SESSION }) })
    renderLogin()
    await waitFor(() => expect(screen.getByText('HOME PAGE')).toBeInTheDocument())
  })
})
