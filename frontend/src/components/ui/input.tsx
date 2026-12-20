import * as React from 'react'
import { cn } from '@/lib/utils'

export const Input = React.forwardRef<
  HTMLInputElement,
  React.InputHTMLAttributes<HTMLInputElement>
>(({ className, ...props }, ref) => (
  <input
    ref={ref}
    className={cn(
      'min-h-12 w-full rounded-lg border-2 border-border bg-card px-3 text-base text-foreground placeholder:text-muted-foreground',
      className,
    )}
    {...props}
  />
))
Input.displayName = 'Input'
