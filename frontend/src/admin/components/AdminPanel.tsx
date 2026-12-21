import type { HTMLAttributes, ReactNode } from 'react'
import clsx from 'clsx'

export function AdminPanel({ className, children, ...props }: HTMLAttributes<HTMLDivElement>) {
  return (
    <div className={clsx('rounded-lg border border-border-1 bg-surface-2', className)} {...props}>
      {children}
    </div>
  )
}

export function AdminPanelHead({ eyebrow, title, right }: { eyebrow: string; title: string; right?: ReactNode }) {
  return (
    <div className="flex min-h-[59px] flex-wrap items-center justify-between gap-x-3 gap-y-2 border-b border-[#252e3b] px-[18px] py-2">
      <div>
        <span className="mb-1 block text-[10px] font-bold tracking-wide text-[#647085]">{eyebrow}</span>
        <strong className="block text-[14px] font-semibold text-text-primary">{title}</strong>
      </div>
      {right}
    </div>
  )
}
