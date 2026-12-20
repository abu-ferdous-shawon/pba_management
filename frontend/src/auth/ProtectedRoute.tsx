import { useTranslation } from 'react-i18next'
import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { can, useSession } from '@/auth/session'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { ForbiddenPage } from '@/pages/ForbiddenPage'

/** Gate for signed-in pages. `permission` is a UI convenience; the API enforces it for real. */
export function ProtectedRoute({ permission }: { permission?: string }) {
  const { t } = useTranslation()
  const location = useLocation()
  const { data: session, isPending, isError, refetch } = useSession()

  if (isPending) {
    return (
      <div
        role="status"
        aria-label={t('common.loading')}
        className="mx-auto max-w-md space-y-3 p-6"
      >
        <Skeleton className="h-10" />
        <Skeleton className="h-24" />
      </div>
    )
  }
  if (isError) {
    return (
      <div role="alert" className="mx-auto max-w-md space-y-4 p-6">
        <p>{t('errors.network')}</p>
        <Button onClick={() => void refetch()}>{t('common.retry')}</Button>
      </div>
    )
  }
  if (!session) return <Navigate to="/login" replace state={{ from: location.pathname }} />
  if (permission && !can(session, permission)) return <ForbiddenPage />
  return <Outlet />
}
