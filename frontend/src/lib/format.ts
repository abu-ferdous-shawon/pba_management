/** Locale-aware formatting. All money is whole BDT (integers); all times are shown in Dhaka. */

export type Language = 'en' | 'bn'

const LOCALES: Record<Language, string> = { en: 'en-BD', bn: 'bn-BD' }
export const TIME_ZONE = 'Asia/Dhaka'

/** "৳4,172" (English digits) or "৳৪,১৭২" (Bangla digits). The ledger convention is a ৳ prefix. */
export function formatBDT(amount: number, lang: Language = 'en'): string {
  if (!Number.isInteger(amount)) throw new RangeError('Money must be a whole number of taka')
  const digits = new Intl.NumberFormat(LOCALES[lang], { maximumFractionDigits: 0 }).format(
    Math.abs(amount),
  )
  return `${amount < 0 ? '-' : ''}৳${digits}`
}

export function formatDateTime(iso: string, lang: Language = 'en'): string {
  return new Intl.DateTimeFormat(LOCALES[lang], {
    timeZone: TIME_ZONE,
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(new Date(iso))
}

export function formatTime(iso: string, lang: Language = 'en'): string {
  return new Intl.DateTimeFormat(LOCALES[lang], {
    timeZone: TIME_ZONE,
    hour: 'numeric',
    minute: '2-digit',
  }).format(new Date(iso))
}

/** "1h 05m" / "42m" from whole minutes. */
export function formatMinutes(minutes: number): string {
  const h = Math.floor(minutes / 60)
  const m = minutes % 60
  return h > 0 ? `${h}h ${String(m).padStart(2, '0')}m` : `${m}m`
}
