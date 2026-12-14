import chevronDown from '../../assets/icons/chevron-down.svg'

interface DropdownProps {
  label?: string
  value: string
  options: string[]
  onChange?: (value: string) => void
}

export function Dropdown({ label, value, options, onChange }: DropdownProps) {
  return (
    <label className="flex flex-col gap-1.5">
      {label && <span className="text-[11px] text-text-tertiary">{label}</span>}
      <div className="relative">
        <select
          className="h-[38px] w-[160px] appearance-none rounded border border-border-4 bg-surface-3 px-3 pr-7 text-[12px] text-[#a0aabc] outline-none focus:border-accent-blue"
          value={value}
          onChange={(e) => onChange?.(e.target.value)}
        >
          {options.map((opt) => (
            <option key={opt} value={opt}>
              {opt}
            </option>
          ))}
        </select>
        <img
          src={chevronDown}
          alt=""
          className="pointer-events-none absolute right-2.5 top-1/2 w-2.5 h-1.5 -translate-y-1/2 opacity-70"
        />
      </div>
    </label>
  )
}
