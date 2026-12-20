import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'

export function ForbiddenPage() {
  const { t } = useTranslation()
  return (
    <Card className="mx-auto mt-8 max-w-md space-y-3">
      <h1 className="text-xl font-bold">{t('forbidden.title')}</h1>
      <p className="text-muted-foreground">{t('forbidden.body')}</p>
      <Button asChild>
        <Link to="/">{t('forbidden.back')}</Link>
      </Button>
    </Card>
  )
}
