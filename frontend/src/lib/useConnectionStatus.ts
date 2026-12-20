import { useEffect, useState } from 'react'

/**
 * Browser connectivity. Risky actions (start/stop, payments) must be disabled while offline;
 * `justRestored` lets the UI announce recovery and refetch.
 */
export function useConnectionStatus(): { online: boolean; justRestored: boolean } {
  const [online, setOnline] = useState(() => navigator.onLine)
  const [justRestored, setJustRestored] = useState(false)

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | undefined
    const goOffline = () => {
      setOnline(false)
      setJustRestored(false)
    }
    const goOnline = () => {
      setOnline(true)
      setJustRestored(true)
      timer = setTimeout(() => setJustRestored(false), 4000)
    }
    window.addEventListener('offline', goOffline)
    window.addEventListener('online', goOnline)
    return () => {
      window.removeEventListener('offline', goOffline)
      window.removeEventListener('online', goOnline)
      if (timer) clearTimeout(timer)
    }
  }, [])

  return { online, justRestored }
}
