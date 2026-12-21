import type { ReactNode } from 'react'

export function FilterBar({ children }: { children: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end gap-2.5 rounded-lg border border-border-1 bg-surface-4 p-3">
      {children}
    </div>
  )
}
