import clsx from 'clsx'

interface MetricCardProps {
  label: string
  value: string
  change?: string | null
  meta?: string
  meta2?: string
  dot?: string
  gradient?: boolean
}

export function MetricCard({ label, value, change, meta, meta2, dot, gradient }: MetricCardProps) {
  return (
    <div
      className={clsx(
        'relative flex flex-col items-start overflow-hidden rounded-lg border border-border-1 px-4 py-3.5',
        gradient ? 'bg-gradient-to-br from-[#191a27] to-[#171725]' : 'bg-surface-2',
      )}
    >
      {dot && <span className={clsx('absolute left-0 top-0 h-full w-0.5', dot)} />}
      <div className="flex w-full items-center justify-between">
        <span className="text-[11px] text-text-secondary">{label}</span>
        {dot && <span className={clsx('size-1.5 rounded-full', dot)} />}
      </div>
      <p className="pt-2.5 text-[20px] font-semibold tracking-tight text-text-primary">{value}</p>
      {(meta || change) && (
        <div className="flex w-full items-center justify-between pt-2.5">
          <span className="text-[12px] text-text-muted">{meta}</span>
          {change && <span className="text-[11px] font-semibold text-accent-red">{change}</span>}
        </div>
      )}
      {meta2 && <span className="pt-0.5 text-[12px] text-text-muted">{meta2}</span>}
    </div>
  )
}

export function SimpleMetric({
  label,
  value,
  change,
  meta,
}: {
  label: string
  value: string
  change?: string | null
  meta?: string | null
}) {
  return (
    <div className="flex flex-col items-start rounded-lg border border-border-1 bg-surface-2 px-4 py-3.5">
      <span className="text-[11px] text-text-secondary">{label}</span>
      <p className="pt-2.5 text-[20px] font-semibold text-text-primary">{value}</p>
      {change && <span className="pt-1.5 text-[11px] font-bold text-accent-red">{change}</span>}
      {meta && <span className="pt-1.5 text-[11px] font-semibold text-accent-teal">{meta}</span>}
    </div>
  )
}
