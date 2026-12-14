import { NavLink, useNavigate } from 'react-router-dom'
import clsx from 'clsx'
import { AdminIcon } from './AdminIcon'
import { useAuth } from '../../auth'

const menu = [
  { to: '/admin/dashboard', label: '관리자 대시보드', icon: 'dashboard' as const },
  { to: '/admin/status', label: '데이터 현황', icon: 'database' as const },
  { to: '/admin/collect', label: '데이터 수집', icon: 'download' as const },
  { to: '/admin/history', label: '수집 이력', icon: 'history' as const },
  { to: '/admin/api', label: 'API 관리', icon: 'api' as const },
]

export function AdminSidebar() {
  const navigate = useNavigate()
  const { logout } = useAuth()

  const handleLogout = () => {
    logout()
    navigate('/login')
  }

  return (
    <aside className="fixed inset-y-0 left-0 z-40 flex w-[266px] flex-col border-r border-border-1 bg-surface-1">
      <div className="flex h-[84px] items-center gap-2.5 border-b border-border-1 px-5">
        <div className="flex size-8 items-center justify-center rounded-md bg-[#2d71d5] text-sm font-bold text-white">A</div>
        <div>
          <strong className="block text-[17px] font-bold text-text-primary">APT Analytics</strong>
          <span className="mt-0.5 block text-[11px] font-bold tracking-[1.6px] text-[#778398]">ADMIN CONSOLE</span>
        </div>
      </div>

      <div className="mx-3 mb-0.5 mt-3.5 flex h-[43px] items-center gap-1.5 rounded-md border border-[#254238] bg-[#12221f] px-2.5 text-[#6f847f]">
        <span className="size-1.5 rounded-full bg-[#34d399] shadow-[0_0_0_3px_rgba(52,211,153,0.1)]" />
        <span className="flex-1 text-[11px] font-bold tracking-wide">PRODUCTION</span>
        <b className="text-[11px] font-medium text-[#34d399]">운영</b>
      </div>

      <nav className="px-2.5 py-4">
        <span className="block px-2.5 pb-2 text-[11px] font-bold tracking-[1.3px] text-[#566174]">OPERATIONS</span>
        {menu.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            className={({ isActive }) =>
              clsx(
                'relative flex h-[46px] items-center gap-2.5 rounded-md px-3 text-[13px] text-text-secondary transition-colors',
                isActive ? 'bg-[#1c2838] text-[#eff6ff]' : 'hover:bg-[#171e29] hover:text-[#e4e9f0]',
              )
            }
          >
            {({ isActive }) => (
              <>
                {isActive && <span className="absolute -left-2.5 h-5 w-0.5 rounded-r bg-accent-blue" />}
                <AdminIcon name={item.icon} className={isActive ? 'text-accent-blue' : undefined} />
                <span className="flex-1">{item.label}</span>
              </>
            )}
          </NavLink>
        ))}
      </nav>

      <div className="mt-auto border-t border-border-1 p-2.5">
        <button
          type="button"
          onClick={() => navigate('/dashboard')}
          className="flex h-[43px] w-full items-center gap-2.5 rounded-md px-3 text-[13px] text-text-secondary hover:bg-[#171e29]"
        >
          <AdminIcon name="external" />
          사용자 페이지 이동
        </button>
        <NavLink
          to="/admin/settings"
          className={({ isActive }) =>
            clsx(
              'flex h-[43px] w-full items-center gap-2.5 rounded-md px-3 text-[13px] text-text-secondary hover:bg-[#171e29]',
              isActive && 'bg-[#1c2838] text-[#eff6ff]',
            )
          }
        >
          <AdminIcon name="settings" />
          관리자 설정
        </NavLink>
        <button
          type="button"
          onClick={handleLogout}
          className="flex h-[43px] w-full items-center gap-2.5 rounded-md px-3 text-[13px] text-[#786d73] hover:bg-[#171e29]"
        >
          <AdminIcon name="logout" />
          로그아웃
        </button>
      </div>
    </aside>
  )
}
