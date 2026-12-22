import { NavLink, useNavigate } from 'react-router-dom'
import clsx from 'clsx'
import { AdminIcon } from './AdminIcon'
import { useAuth } from '../../auth'
import { SidebarShell, type SidebarNavItem } from '../../components/layout/SidebarShell'

const menu: SidebarNavItem[] = [
  { to: '/admin/dashboard', label: '관리자 대시보드', icon: (active) => <AdminIcon name="dashboard" size={18} className={active ? 'text-accent-blue' : undefined} /> },
  { to: '/admin/status', label: '데이터 현황', icon: (active) => <AdminIcon name="database" size={18} className={active ? 'text-accent-blue' : undefined} /> },
  { to: '/admin/collect', label: '데이터 수집', icon: (active) => <AdminIcon name="download" size={18} className={active ? 'text-accent-blue' : undefined} /> },
  { to: '/admin/history', label: '수집 이력', icon: (active) => <AdminIcon name="history" size={18} className={active ? 'text-accent-blue' : undefined} /> },
  { to: '/admin/api', label: 'API 관리', icon: (active) => <AdminIcon name="api" size={18} className={active ? 'text-accent-blue' : undefined} /> },
  { to: '/admin/users', label: '사용자 관리', icon: (active) => <AdminIcon name="user" size={18} className={active ? 'text-accent-blue' : undefined} /> },
]

export function AdminSidebar({ open = false }: { open?: boolean }) {
  const navigate = useNavigate()
  const { logout } = useAuth()

  const handleLogout = () => {
    logout()
    navigate('/login')
  }

  return (
    <SidebarShell
      position="fixed"
      className={clsx(
        'max-w-[86vw] transition-transform duration-200 md:max-w-none md:translate-x-0 md:transition-none',
        open ? 'translate-x-0' : '-translate-x-full',
      )}
      subtitle="ADMIN CONSOLE"
      sectionLabel="OPERATIONS"
      navItems={menu}
    >
      <div className="border-t border-border-1 px-2.5 py-2">
        <NavLink
          to="/admin/settings"
          className={({ isActive }) =>
            clsx(
              'flex h-[38px] w-full items-center gap-2.5 rounded-md px-3 text-[13px] text-text-secondary hover:bg-[#171e29]',
              isActive && 'bg-[#1c2838] text-[#eff6ff]',
            )
          }
        >
          <AdminIcon name="settings" size={18} />
          관리자 설정
        </NavLink>
        <button
          type="button"
          data-close-drawer
          onClick={() => navigate('/dashboard')}
          className="flex h-[38px] w-full items-center gap-2.5 rounded-md px-3 text-[13px] text-text-secondary hover:bg-[#171e29]"
        >
          <AdminIcon name="external" size={18} />
          사용자 페이지로 이동
        </button>
        <button
          type="button"
          data-close-drawer
          onClick={handleLogout}
          className="flex h-[38px] w-full items-center gap-2.5 rounded-md px-3 text-[13px] text-[#786d73] hover:bg-[#171e29]"
        >
          <AdminIcon name="logout" size={18} />
          로그아웃
        </button>
      </div>
    </SidebarShell>
  )
}
