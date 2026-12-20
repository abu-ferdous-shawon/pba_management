import { WifiOff } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { useConnectionStatus } from '@/lib/useConnectionStatus'

/** Shown the moment the browser goes offline. Screen readers are alerted immediately. */
export function ConnectionBanner() {
  const { t } = useTranslation()
  const { online, justRestored } = useConnectionStatus()
  if (online && !justRestored) return null
  return online ? (
    <div role="status" className="bg-free px-4 py-2 text-center font-semibold text-background">
      {t('connection.restored')}
    </div>
  ) : (
    <div
      role="alert"
      className="flex items-center justify-center gap-2 bg-alert px-4 py-3 text-center font-semibold text-background"
    >
      <WifiOff aria-hidden="true" className="size-5 shrink-0" />
      {t('connection.lost')}
    </div>
  )
}
