import clsx from 'clsx'
import type { JobState } from '../types'

const LABELS: Record<JobState, string> = {
  success: '성공',
  failed: '실패',
  warning: '일부 실패',
  previewed: '미반영',
}

const STYLES: Record<JobState, string> = {
  success: 'border-[#24584b] bg-[#15312b] text-[#34d399]',
  failed: 'border-[#63313a] bg-[#321b22] text-accent-red',
  warning: 'border-[#665326] bg-[#352c1a] text-accent-amber',
  previewed: 'border-[#2f527d] bg-[#192d45] text-accent-blue',
}

export function StateBadge({ state }: { state: JobState }) {
  return (
    <span className={clsx('inline-flex items-center gap-1.5 whitespace-nowrap rounded border px-1.5 py-1 text-[12px]', STYLES[state])}>
      <i className="size-1.5 rounded-full bg-current" />
      {LABELS[state]}
    </span>
  )
}
