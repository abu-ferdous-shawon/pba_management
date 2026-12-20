import { useTranslation } from 'react-i18next'
import { useSession } from '@/auth/session'
import { Card } from '@/components/ui/card'

export function HomePage() {
  const { t } = useTranslation()
  const { data: session } = useSession()
  if (!session) return null
  return (
    <Card className="space-y-2">
      <h1 className="text-2xl font-bold">{t('home.welcome', { name: session.user.full_name })}</h1>
      <p className="font-semibold text-primary">
        {t('home.role', { role: t(`roles.${session.user.role}`) })}
      </p>
      <p className="text-muted-foreground">{t('home.ready')}</p>
    </Card>
  )
}
