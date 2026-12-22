import bellIcon from '../../assets/icons/bell.svg'
import { useApartment } from '../../context/ApartmentContext'
import { useAuth } from '../../auth'
import { HeaderShell } from './HeaderShell'

export function Header({ onMenuClick }: { onMenuClick?: () => void }) {
  const { selected } = useApartment()
  const { user, isGuest } = useAuth()

  return (
    <HeaderShell
      className="px-4 md:px-6"
      left={
        <>
          <button
            type="button"
            onClick={onMenuClick}
            aria-label="메뉴 열기"
            className="-ml-1.5 flex size-10 shrink-0 items-center justify-center rounded-md text-text-secondary hover:bg-surface-3 md:hidden"
          >
            <svg width="20" height="20" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" aria-hidden="true">
              <path d="M3 5.5H17M3 10H17M3 14.5H17" />
            </svg>
          </button>
          <div className="flex min-w-0 flex-col">
            <span className="text-[11px] text-text-tertiary">현재 분석 단지</span>
            <span className="truncate text-[14px] font-bold text-text-primary">{selected ? selected.name : '관심 단지 없음'}</span>
          </div>
        </>
      }
      right={
        <>
          <button type="button" aria-label="알림" className="flex size-10 items-center justify-center">
            <img src={bellIcon} alt="" className="size-[18px]" />
          </button>

          <span className="hidden text-[12px] font-bold text-text-primary sm:inline">
            {user?.name ?? (isGuest ? '게스트' : '')}
          </span>
        </>
      }
    />
  )
}
