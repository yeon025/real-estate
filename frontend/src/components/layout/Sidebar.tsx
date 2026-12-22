import { useNavigate } from 'react-router-dom'
import clsx from 'clsx'
import { Icon } from '../ui/Icon'
import { useApartment } from '../../context/ApartmentContext'
import { useAuth } from '../../auth'
import { SidebarShell, type SidebarNavItem } from './SidebarShell'

const NAV_ICON_PATHS = {
  dashboard: (
    <>
      <path d="M3 2.25H6.75C7.16421 2.25 7.5 2.58579 7.5 3V6.75C7.5 7.16421 7.16421 7.5 6.75 7.5H3C2.58579 7.5 2.25 7.16421 2.25 6.75V3C2.25 2.58579 2.58579 2.25 3 2.25Z" />
      <path d="M11.25 2.25H15C15.4142 2.25 15.75 2.58579 15.75 3V6.75C15.75 7.16421 15.4142 7.5 15 7.5H11.25C10.8358 7.5 10.5 7.16421 10.5 6.75V3C10.5 2.58579 10.8358 2.25 11.25 2.25Z" />
      <path d="M3 10.5H6.75C7.16421 10.5 7.5 10.8358 7.5 11.25V15C7.5 15.4142 7.16421 15.75 6.75 15.75H3C2.58579 15.75 2.25 15.4142 2.25 15V11.25C2.25 10.8358 2.58579 10.5 3 10.5Z" />
      <path d="M11.25 10.5H15C15.4142 10.5 15.75 10.8358 15.75 11.25V15C15.75 15.4142 15.4142 15.75 15 15.75H11.25C10.8358 15.75 10.5 15.4142 10.5 15V11.25C10.5 10.8358 10.8358 10.5 11.25 10.5Z" />
    </>
  ),
  transactions: (
    <>
      <path d="M3 14.25V3.75" />
      <path d="M3 14.25H15" />
      <path d="M5.25 11.25L8.25 7.5L10.5 9.75L14.25 4.5" />
    </>
  ),
  official: (
    <>
      <path d="M3 15.75V2.25H11.25V15.75" />
      <path d="M11.25 6.75H15V15.75" />
      <path d="M6 5.25H8.25M6 8.25H8.25M6 11.25H8.25M1.5 15.75H16.5" />
    </>
  ),
  ai: (
    <>
      <path d="M9 2.25L10.4 6.6L14.75 8L10.4 9.4L9 13.75L7.6 9.4L3.25 8L7.6 6.6L9 2.25Z" />
      <path d="M14 12.5V15.5M12.5 14H15.5" />
    </>
  ),
} as const

function NavIcon({ name, active }: { name: keyof typeof NAV_ICON_PATHS; active: boolean }) {
  return (
    <svg
      width={18}
      height={18}
      viewBox="0 0 18 18"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.275"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className={clsx('shrink-0', active ? 'text-accent-blue' : 'text-text-secondary')}
    >
      {NAV_ICON_PATHS[name]}
    </svg>
  )
}

const navItems: SidebarNavItem[] = [
  { to: '/dashboard', label: '대시보드', icon: (active) => <NavIcon name="dashboard" active={active} /> },
  { to: '/transactions', label: '실거래가 분석', icon: (active) => <NavIcon name="transactions" active={active} /> },
  { to: '/official-value', label: '공시가격 분석', icon: (active) => <NavIcon name="official" active={active} /> },
  { to: '/ai-analysis', label: 'AI 분석', icon: (active) => <NavIcon name="ai" active={active} /> },
]

export function Sidebar() {
  const navigate = useNavigate()
  const { user, isGuest } = useAuth()
  const { apartments, selectedIndex, selectApartment, removeFavorite, openSearchModal, openLogoutModal } =
    useApartment()

  const handleSelect = (index: number) => {
    selectApartment(index)
    navigate('/dashboard')
  }

  return (
    <SidebarShell subtitle="DATA TERMINAL" sectionLabel="Analytics" navItems={navItems}>
      <div className="border-t border-border-1 px-2.5 pb-3 pt-4">
        <div className="flex items-start justify-between px-2.5 pb-2">
          <span className="text-[11px] font-bold uppercase tracking-[1.3px] text-text-muted">관심 아파트</span>
          <span className="text-[11px] font-bold uppercase tracking-[1.3px] text-text-muted">{apartments.length}</span>
        </div>
        <div className="scroll-hover -mr-1 max-h-[240px] overflow-y-auto pr-1">
          {apartments.map((apt, index) => {
            const active = index === selectedIndex
            return (
              <div
                key={apt.id}
                className={clsx('group flex h-12 w-full items-center rounded-md px-2.5', active && 'bg-[#171e29]')}
              >
                <button type="button" data-close-drawer onClick={() => handleSelect(index)} className="flex min-w-0 flex-1 items-center gap-2.5 text-left">
                  <span
                    className={clsx(
                      'size-1.5 shrink-0 rounded-full',
                      active ? 'bg-accent-blue shadow-[0_0_0_3px_rgba(96,165,250,0.13)]' : 'bg-[#3e495a]',
                    )}
                  />
                  <span className="flex flex-col">
                    <span className={clsx('text-[12px] font-medium', active ? 'text-[#eef2f8]' : 'text-text-secondary')}>
                      {apt.name}
                    </span>
                    <span className="text-[10px] text-text-muted">{apt.dong}</span>
                  </span>
                </button>
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation()
                    void removeFavorite(apt.id)
                  }}
                  aria-label={`${apt.name} 관심 아파트 삭제`}
                  className="shrink-0 rounded p-1 text-text-muted hover:text-accent-red md:opacity-0 md:group-hover:opacity-100"
                >
                  <Icon name="close" size={14} />
                </button>
              </div>
            )
          })}
        </div>
        <button
          type="button"
          data-close-drawer
          onClick={() => openSearchModal()}
          className="mt-2 flex h-9 w-full items-center justify-center gap-1.5 rounded-md border border-dashed border-[#344052] text-[11px] text-text-secondary hover:border-accent-blue hover:text-accent-blue"
        >
          <Icon name="plus" size={16} />
          관심 아파트 추가
        </button>
      </div>

      <div className="border-t border-border-1 px-2.5 py-2">
        {isGuest && (
          <button
            type="button"
            data-close-drawer
            onClick={() => navigate('/login')}
            className="mb-1.5 flex w-full items-center gap-3 rounded-md border border-dashed border-[#344255] px-3.5 py-3 text-left text-[13px] leading-[1.5] text-[#89b9f3] hover:border-[#5486bf] hover:bg-[#182538]"
          >
            <Icon name="shield" size={18} className="shrink-0" />
            로그인하면 즐겨찾기가 계정에 저장돼요
          </button>
        )}
        {user?.role === 'admin' && (
          <button
            type="button"
            data-close-drawer
            onClick={() => navigate('/admin/dashboard')}
            className="flex h-[38px] w-full items-center gap-2.5 rounded-md px-3 text-[13px] text-text-secondary hover:bg-surface-3"
          >
            <Icon name="shield" />
            관리자 페이지로 이동
          </button>
        )}
        <button
          type="button"
          data-close-drawer
          onClick={openLogoutModal}
          className="flex h-[38px] w-full items-center gap-2.5 rounded-md px-3 text-[13px] text-text-secondary hover:bg-surface-3"
        >
          <Icon name="logout" />
          {isGuest ? '게스트 모드 종료' : '로그아웃'}
        </button>
      </div>
    </SidebarShell>
  )
}
