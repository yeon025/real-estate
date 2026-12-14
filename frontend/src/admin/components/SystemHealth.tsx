import clsx from 'clsx'
import { AdminIcon } from './AdminIcon'
import { AdminPanel, AdminPanelHead } from './AdminPanel'

export interface SystemHealthItem {
  label: string
  detail: string
  value: string
  ok: boolean
}

export function SystemHealth({ items }: { items: SystemHealthItem[] }) {
  const allOk = items.every((item) => item.ok)
  return (
    <AdminPanel>
      <AdminPanelHead
        eyebrow="SYSTEM HEALTH"
        title="시스템 상태"
        right={
          <span className={clsx('text-[10px] font-bold tracking-wide', allOk ? 'text-[#34d399]' : 'text-accent-amber')}>
            {allOk ? 'ALL SYSTEMS NORMAL' : 'ATTENTION NEEDED'}
          </span>
        }
      />
      <div className="px-3.5 py-1">
        {items.map((item) => (
          <div key={item.label} className="flex items-center gap-2.5 border-b border-[#252d38] py-2.5 last:border-0">
            <span
              className={clsx(
                'grid size-[28px] place-items-center rounded',
                item.ok ? 'bg-[#15312b] text-[#34d399]' : 'bg-[#321b22] text-accent-red',
              )}
            >
              <AdminIcon name={item.ok ? 'check' : 'alert'} size={17} />
            </span>
            <p className="flex-1">
              <strong className="block text-[12px] font-medium text-text-primary">{item.label}</strong>
              <small className="mt-0.5 block text-[10px] text-[#5d697b]">{item.detail}</small>
            </p>
            <b className="text-[11px] font-medium text-[#8f9aac]">{item.value}</b>
          </div>
        ))}
      </div>
    </AdminPanel>
  )
}
