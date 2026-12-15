import type { ReactNode } from 'react'
import clsx from 'clsx'

export function HeaderShell({
  left,
  right,
  className,
}: {
  left: ReactNode
  right: ReactNode
  className?: string
}) {
  return (
    <header
      className={clsx(
        'flex h-[76px] shrink-0 items-center justify-between border-b border-border-1 bg-surface-0/95 backdrop-blur',
        className,
      )}
    >
      <div className="flex items-center gap-3.5">{left}</div>
      <div className="flex items-center gap-3.5">{right}</div>
    </header>
  )
}
