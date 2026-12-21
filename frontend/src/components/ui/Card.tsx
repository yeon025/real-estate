import type { HTMLAttributes, ReactNode } from 'react'
import clsx from 'clsx'

interface CardProps extends HTMLAttributes<HTMLDivElement> {
  children: ReactNode
}

export function Card({ className, children, ...props }: CardProps) {
  return (
    <div
      className={clsx(
        'rounded-lg border border-border-1 bg-surface-2',
        className,
      )}
      {...props}
    >
      {children}
    </div>
  )
}

interface CardHeaderProps {
  eyebrow: string
  title: string
  right?: ReactNode
}

export function CardHeader({ eyebrow, title, right }: CardHeaderProps) {
  return (
    <div className="flex min-h-[54px] flex-wrap items-center justify-between gap-x-3 gap-y-2 border-b border-border-2 px-4 py-2">
      <div>
        <p className="text-[9px] font-bold tracking-[1.5px] text-text-muted">{eyebrow}</p>
        <p className="pt-1 text-[15px] font-semibold text-text-primary">{title}</p>
      </div>
      {right}
    </div>
  )
}
