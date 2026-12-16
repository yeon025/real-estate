import clsx from 'clsx'

const STYLES: Record<string, string> = {
  긍정적: 'border-[#225d58] bg-[#163330] text-[#43d9c3]',
  중립: 'border-[#4d5664] bg-[#1c232e] text-text-secondary',
  부정적: 'border-[#6b2a33] bg-[#3a1920] text-accent-red',
  '판단 유보': 'border-[#8b6d2a] bg-[#3e341a] text-accent-amber',
}

export function VerdictBadge({ verdict }: { verdict: string }) {
  return (
    <span
      className={clsx(
        'inline-flex items-center rounded border px-2 py-1 text-[11px] font-semibold',
        STYLES[verdict] ?? STYLES['중립'],
      )}
    >
      종합 판단 · {verdict}
    </span>
  )
}
