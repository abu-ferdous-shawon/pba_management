import { LogOut, Moon, Sun } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useLogout, useSession } from '@/auth/session'
import { ConnectionBanner } from '@/components/layout/ConnectionBanner'
import { Button } from '@/components/ui/button'
import { setLanguage } from '@/i18n'
import type { Language } from '@/lib/format'
import { cn } from '@/lib/utils'
import { useTheme } from '@/lib/useTheme'

const LANGUAGES: { code: Language; label: string }[] = [
  { code: 'en', label: 'EN' },
  { code: 'bn', label: 'বাংলা' },
]

export function AppShell() {
  const { t, i18n } = useTranslation()
  const { data: session } = useSession()
  const logout = useLogout()
  const navigate = useNavigate()
  const { theme, toggle } = useTheme()

  const signOut = () => logout.mutate(undefined, { onSettled: () => navigate('/login') })

  return (
    <div className="min-h-dvh">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:bg-card focus:p-3"
      >
        Skip to content
      </a>
      <ConnectionBanner />
      <header className="border-b border-border bg-card">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-3 px-4 py-2">
          <div className="mr-auto">
            <p className="text-lg font-bold leading-tight">{t('app.name')}</p>
            <p className="text-sm text-muted-foreground">{t('app.club')}</p>
          </div>

          <div role="group" aria-label={t('common.language')} className="flex gap-1">
            {LANGUAGES.map(({ code, label }) => (
              <Button
                key={code}
                variant={i18n.language === code ? 'primary' : 'outline'}
                aria-pressed={i18n.language === code}
                onClick={() => setLanguage(code)}
                lang={code}
              >
                {label}
              </Button>
            ))}
          </div>

          <Button
            variant="outline"
            onClick={toggle}
            aria-label={theme === 'dark' ? t('common.lightMode') : t('common.darkMode')}
          >
            {theme === 'dark' ? <Sun aria-hidden="true" /> : <Moon aria-hidden="true" />}
          </Button>

          {session && (
            <Button variant="ghost" onClick={signOut} disabled={logout.isPending}>
              <LogOut aria-hidden="true" className="size-5" />
              {t('common.signOut')}
            </Button>
          )}
        </div>
        <nav aria-label={t('nav.main')} className="mx-auto flex max-w-6xl gap-1 px-4 pb-2">
          <NavLink
            to="/"
            end
            className={({ isActive }) =>
              cn(
                'inline-flex min-h-11 items-center rounded-lg px-4 font-semibold',
                isActive ? 'bg-primary text-primary-foreground' : 'hover:bg-muted',
              )
            }
          >
            {t('nav.home')}
          </NavLink>
        </nav>
      </header>
      <main id="main" className="mx-auto max-w-6xl p-4">
        <Outlet />
      </main>
    </div>
  )
}
