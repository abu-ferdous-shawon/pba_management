import { cn } from '@/lib/utils'

/** Loading placeholder. Decorative: screen readers get the surrounding status text instead. */
export function Skeleton({ className }: { className?: string }) {
  return <div aria-hidden="true" className={cn('animate-pulse rounded-lg bg-muted', className)} />
}
