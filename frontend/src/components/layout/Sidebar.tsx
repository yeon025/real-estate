import { NavLink, useNavigate } from 'react-router-dom'
import clsx from 'clsx'
import { Icon } from '../ui/Icon'
import { useApartment } from '../../context/ApartmentContext'
import { useAuth } from '../../auth'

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
  integrated: (
    <>
      <path d="M9 2.25L2.25 6L9 9.75L15.75 6L9 2.25Z" />
      <path d="M2.25 9L9 12.75L15.75 9" />
      <path d="M2.25 12L9 15.75L15.75 12" />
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

const navItems = [
  { to: '/dashboard', label: '대시보드', icon: 'dashboard' as const },
  { to: '/transactions', label: '실거래가 분석', icon: 'transactions' as const },
  { to: '/official-value', label: '공시가격 분석', icon: 'official' as const },
  { to: '/integrated', label: '통합 가격 분석', icon: 'integrated' as const },
]

export function Sidebar() {
  const navigate = useNavigate()
  const { user } = useAuth()
  const { apartments, selectedIndex, selectApartment, openSearchModal, openLogoutModal } = useApartment()

  const handleSelect = (index: number) => {
    selectApartment(index)
    navigate('/dashboard')
  }

  return (
    <aside className="flex h-screen w-[244px] shrink-0 flex-col border-r border-border-1 bg-surface-1">
      <div className="flex h-[76px] items-center gap-3 border-b border-border-1 px-5">
        <div className="flex size-8 items-center justify-center rounded-md bg-[#2d71d5] text-sm font-bold text-white">A</div>
        <div>
          <p className="text-[17px] font-bold tracking-tight text-text-primary">APT Analytics</p>
          <p className="text-[11px] font-semibold tracking-[1.4px] text-text-tertiary">PROPERTY DATA TERMINAL</p>
        </div>
      </div>

      <nav className="flex flex-col gap-0.5 px-2.5 py-4">
        <p className="px-2.5 pb-2 text-[11px] font-bold uppercase tracking-[1.3px] text-text-muted">Analytics</p>
        {navItems.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            className={({ isActive }) =>
              clsx(
                'relative flex h-10 items-center gap-2.5 rounded-md px-3 text-[13px] transition-colors',
                isActive ? 'bg-[#1c2838] text-[#eaf2ff]' : 'text-text-secondary hover:bg-surface-3',
              )
            }
          >
            {({ isActive }) => (
              <>
                {isActive && <span className="absolute -left-2.5 h-[18px] w-0.5 rounded-r bg-accent-blue" />}
                <NavIcon name={item.icon} active={isActive} />
                {item.label}
              </>
            )}
          </NavLink>
        ))}
      </nav>

      <div className="flex flex-1 flex-col justify-end">
        <div className="border-t border-border-1 px-2.5 pb-3 pt-4">
          <div className="flex items-start justify-between px-2.5 pb-2">
            <span className="text-[11px] font-bold uppercase tracking-[1.3px] text-text-muted">관심 아파트</span>
            <span className="text-[11px] font-bold uppercase tracking-[1.3px] text-text-muted">{apartments.length}</span>
          </div>
          {apartments.slice(0, 3).map((apt, index) => {
            const active = index === selectedIndex
            return (
              <button
                key={apt.name}
                type="button"
                onClick={() => handleSelect(index)}
                className={clsx(
                  'flex w-full items-center gap-2.5 rounded-md px-2.5 py-2.5 text-left',
                  active && 'bg-[#171e29]',
                )}
              >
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
            )
          })}
          <button
            type="button"
            onClick={() => openSearchModal()}
            className="mt-2 flex h-9 w-full items-center justify-center gap-1.5 rounded-md border border-dashed border-[#344052] text-[11px] text-text-secondary hover:border-accent-blue hover:text-accent-blue"
          >
            <Icon name="plus" size={16} />
            관심 아파트 추가
          </button>
        </div>

        <div className="border-t border-border-1 px-2.5 py-2">
          {user?.role === 'admin' && (
            <button
              type="button"
              onClick={() => navigate('/admin/dashboard')}
              className="flex h-[38px] w-full items-center gap-2.5 rounded-md px-3 text-[13px] text-text-secondary hover:bg-surface-3"
            >
              <Icon name="shield" />
              관리자 페이지로 이동
            </button>
          )}
          <button
            type="button"
            onClick={openLogoutModal}
            className="flex h-[38px] w-full items-center gap-2.5 rounded-md px-3 text-[13px] text-text-secondary hover:bg-surface-3"
          >
            <Icon name="logout" />
            로그아웃
          </button>
        </div>
      </div>
    </aside>
  )
}
