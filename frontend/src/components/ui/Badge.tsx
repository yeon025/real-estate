import clsx from 'clsx'

const tagStyles: Record<string, string> = {
  매매: 'bg-[#1c3655] text-[#76b5ff]',
  전세: 'bg-[#173b39] text-[#50dec9]',
  월세: 'bg-[#3e341a] text-[#f7cb63]',
}

export function DealTag({ type }: { type: '매매' | '전세' | '월세' }) {
  return (
    <span
      className={clsx(
        'inline-flex h-[20px] min-w-[36px] items-center justify-center rounded px-2 text-[10px] font-medium',
        tagStyles[type],
      )}
    >
      {type}
    </span>
  )
}

export function StatusBadge({
  label,
  tone = 'ok',
}: {
  label: string
  tone?: 'ok' | 'warn' | 'danger'
}) {
  const styles: Record<string, string> = {
    ok: 'bg-[#163330] border-[#225d58] text-[#43d9c3]',
    warn: 'bg-[#3e341a] border-[#8b6d2a] text-accent-amber',
    danger: 'bg-[#3a1920] border-[#6b2a33] text-accent-red',
  }
  return (
    <span
      className={clsx(
        'inline-flex items-center gap-1 rounded border px-2 py-1 text-[10px] font-medium',
        styles[tone],
      )}
    >
      <span className="size-1.5 rounded-full bg-current" />
      {label}
    </span>
  )
}

export function DemoBadge() {
  return (
    <span className="inline-flex items-center rounded border border-[#8b6d2a] px-1.5 py-0.5 text-[9px] font-bold tracking-wide text-accent-amber">
      DEMO
    </span>
  )
}
