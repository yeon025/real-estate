import clsx from 'clsx'

interface PillTabsProps {
  options: string[]
  value: string
  onChange: (value: string) => void
}

export function PillTabs({ options, value, onChange }: PillTabsProps) {
  return (
    <div className="flex items-start rounded-md border border-border-4 bg-surface-3 p-0.5">
      {options.map((opt) => (
        <button
          key={opt}
          type="button"
          onClick={() => onChange(opt)}
          className={clsx(
            'min-w-[40px] rounded px-2.5 py-1.5 text-[11px] transition-colors',
            value === opt
              ? 'bg-[#25364b] text-[#8fc1ff]'
              : 'text-text-tertiary hover:text-text-secondary',
          )}
        >
          {opt}
        </button>
      ))}
    </div>
  )
}

interface UnderlineTabsProps {
  options: string[]
  value: string
  onChange: (value: string) => void
}

export function UnderlineTabs({ options, value, onChange }: UnderlineTabsProps) {
  return (
    <div className="flex h-[44px] w-full items-start border-b border-border-1">
      {options.map((opt) => (
        <button
          key={opt}
          type="button"
          onClick={() => onChange(opt)}
          className={clsx(
            'flex h-full min-w-[90px] items-center justify-center border-b-2 px-4 text-[13px] transition-colors',
            value === opt
              ? 'border-accent-blue text-[#9dc9ff]'
              : 'border-transparent text-text-tertiary hover:text-text-secondary',
          )}
        >
          {opt}
        </button>
      ))}
    </div>
  )
}

interface LegendToggleProps {
  color: string
  label: string
  active: boolean
  onToggle: () => void
}

export function LegendToggle({ color, label, active, onToggle }: LegendToggleProps) {
  return (
    <button
      type="button"
      onClick={onToggle}
      className={clsx(
        'flex items-center gap-1.5 rounded border px-2 py-1.5 text-[10px] transition-colors',
        active ? 'border-[#293441] bg-surface-3 text-[#aab3c0]' : 'border-transparent text-[#637084]',
      )}
    >
      <span className="h-0.5 w-[9px] rounded-full" style={{ backgroundColor: color }} />
      {label}
      <span className="text-[9px] text-[#566173]">{active ? '표시' : '숨김'}</span>
    </button>
  )
}
