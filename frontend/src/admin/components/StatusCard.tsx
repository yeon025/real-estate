import { AdminIcon } from './AdminIcon'
import { StateBadge } from './StateBadge'
import type { JobState } from '../types'

export function StatusCard({
  icon = 'database',
  color,
  label,
  value,
  primaryLabel,
  primary,
  secondaryLabel,
  secondary,
  state,
}: {
  icon?: 'database' | 'api' | 'user'
  color: string
  label: string
  value: string
  primaryLabel: string
  primary: string
  secondaryLabel: string
  secondary: string
  state?: JobState
}) {
  return (
    <article className="relative overflow-hidden rounded-lg border border-border-1 bg-surface-2 p-[18px]">
      <span className="absolute inset-y-0 left-0 w-0.5" style={{ background: color }} />
      <div className="mb-3.5 flex items-center justify-between">
        <div className="grid size-[32px] place-items-center rounded-md" style={{ background: `${color}21`, color }}>
          <AdminIcon name={icon} />
        </div>
        {state && <StateBadge state={state} />}
      </div>
      <span className="text-[12px] text-[#7f8999]">{label}</span>
      <strong className="mt-1.5 block text-[23px] font-semibold tracking-tight text-text-primary">{value}</strong>
      <div className="mt-3.5 grid grid-cols-2 gap-2 border-t border-[#252e3a] pt-2.5">
        <p>
          <span className="block text-[10px] text-[#5f6a7c]">{primaryLabel}</span>
          <b className="mt-1 block text-[11px] font-medium text-[#9da7b6]">{primary}</b>
        </p>
        <p className="border-l border-[#252e3a] pl-2.5">
          <span className="block text-[10px] text-[#5f6a7c]">{secondaryLabel}</span>
          <b className="mt-1 block text-[11px] font-medium text-[#9da7b6]">{secondary}</b>
        </p>
      </div>
    </article>
  )
}
