import bellIcon from '../../assets/icons/bell.svg'
import { Icon } from '../ui/Icon'
import { useApartment } from '../../context/ApartmentContext'
import { useAuth } from '../../auth'

export function Header() {
  const { selected, openSearchModal } = useApartment()
  const { user } = useAuth()
  const initials = user?.name ? user.name.slice(0, 2) : ''

  return (
    <header className="flex h-[76px] items-center justify-between border-b border-border-2 bg-surface-0/95 px-6 backdrop-blur">
      <div className="flex items-center gap-3.5">
        <div className="flex flex-col">
          <span className="text-[11px] text-text-tertiary">현재 분석 단지</span>
          <span className="text-[14px] font-bold text-text-primary">{selected ? selected.name : '관심 단지 없음'}</span>
        </div>
      </div>

      <div className="flex items-center gap-3.5">
        <button
          type="button"
          onClick={() => openSearchModal()}
          className="flex h-[34px] w-[220px] items-center gap-2 rounded-md border border-border-1 bg-surface-3 px-2.5 text-[12px] text-text-tertiary"
        >
          <Icon name="search" />
          <span className="flex-1 text-left">아파트 검색</span>
          <kbd className="rounded border border-border-4 px-1.5 py-0.5 font-mono text-[9px] text-text-muted">⌘ K</kbd>
        </button>

        <div className="flex items-center gap-2 border-x border-border-2 px-3.5">
          <span className="size-1.5 rounded-full bg-accent-teal shadow-[0_0_0_3px_rgba(45,212,191,0.09)]" />
          <div className="flex flex-col">
            <span className="text-[8px] tracking-wide text-text-muted">LAST UPDATED</span>
            <span className="text-[11px] font-medium text-text-secondary">2025.03.28 09:42</span>
          </div>
        </div>

        <button type="button" aria-label="알림">
          <img src={bellIcon} alt="" className="size-[18px]" />
        </button>

        <div className="flex items-center gap-2">
          <div className="flex size-8 items-center justify-center rounded-full bg-[#293548] text-[12px] font-semibold text-[#b9c7d9]">
            {initials}
          </div>
          <div className="flex flex-col">
            <span className="text-[12px] font-bold text-text-primary">{user?.name ?? ''}</span>
            <span className="text-[10px] text-text-muted">{user?.role === 'admin' ? '관리자' : '개인 투자자'}</span>
          </div>
        </div>
      </div>
    </header>
  )
}
