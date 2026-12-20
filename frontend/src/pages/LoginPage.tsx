import { Eye, EyeOff } from 'lucide-react'
import { useId, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Navigate, useLocation } from 'react-router-dom'
import { useLogin, useSession } from '@/auth/session'
import { ConnectionBanner } from '@/components/layout/ConnectionBanner'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { ApiError } from '@/lib/api'

export function LoginPage() {
  const { t } = useTranslation()
  const location = useLocation()
  const { data: session } = useSession()
  const login = useLogin()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [show, setShow] = useState(false)
  const ids = { user: useId(), pass: useId(), error: useId() }

  if (session) {
    const from = (location.state as { from?: string } | null)?.from ?? '/'
    return <Navigate to={from} replace />
  }

  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (!login.isPending) login.mutate({ username: username.trim(), password })
  }

  const message =
    login.error instanceof ApiError
      ? login.error.isNetwork
        ? t('errors.network')
        : login.error.message
      : login.error
        ? t('errors.generic')
        : null

  return (
    <div className="min-h-dvh">
      <ConnectionBanner />
      <main className="mx-auto flex max-w-md flex-col justify-center gap-6 p-4 pt-12">
        <header className="text-center">
          <h1 className="text-3xl font-bold">{t('app.name')}</h1>
          <p className="text-muted-foreground">{t('app.club')}</p>
        </header>
        <Card>
          <form onSubmit={submit} className="space-y-4" noValidate>
            <div>
              <h2 className="text-xl font-semibold">{t('login.title')}</h2>
              <p className="text-muted-foreground">{t('login.subtitle')}</p>
            </div>

            <div className="space-y-1">
              <label htmlFor={ids.user} className="font-semibold">
                {t('login.username')}
              </label>
              <Input
                id={ids.user}
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                autoComplete="username"
                autoCapitalize="none"
                autoCorrect="off"
                spellCheck={false}
                required
                aria-describedby={message ? ids.error : undefined}
              />
            </div>

            <div className="space-y-1">
              <label htmlFor={ids.pass} className="font-semibold">
                {t('login.password')}
              </label>
              <div className="flex gap-2">
                <Input
                  id={ids.pass}
                  type={show ? 'text' : 'password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  autoComplete="current-password"
                  required
                  aria-describedby={message ? ids.error : undefined}
                />
                <Button
                  variant="outline"
                  onClick={() => setShow((s) => !s)}
                  aria-label={show ? t('login.hidePassword') : t('login.showPassword')}
                  aria-pressed={show}
                >
                  {show ? <EyeOff aria-hidden="true" /> : <Eye aria-hidden="true" />}
                </Button>
              </div>
            </div>

            {message && (
              <p id={ids.error} role="alert" className="font-semibold text-danger">
                {message}
              </p>
            )}

            <Button
              type="submit"
              size="lg"
              className="w-full"
              disabled={login.isPending || !username.trim() || !password}
            >
              {login.isPending ? t('login.submitting') : t('login.submit')}
            </Button>
          </form>
        </Card>
      </main>
    </div>
  )
}
