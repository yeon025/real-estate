import type { ReactNode } from 'react'
import { NavLink } from 'react-router-dom'
import clsx from 'clsx'

// 사용자 페이지 사이드바(Sidebar.tsx)의 너비/로고 영역/네비게이션 스타일을 기준으로 삼은
// 공통 "틀". 메뉴 목록, 아이콘, 로고 아래 추가 블록(topExtra), 하단 콘텐츠(children)는
// 페이지마다 다르므로 그대로 props로 받는다.
export interface SidebarNavItem {
  to: string
  label: string
  icon: (active: boolean) => ReactNode
}

export function SidebarShell({
  position = 'static',
  className,
  subtitle,
  sectionLabel,
  navItems,
  topExtra,
  children,
}: {
  position?: 'static' | 'fixed'
  className?: string
  subtitle: string
  sectionLabel: string
  navItems: SidebarNavItem[]
  topExtra?: ReactNode
  children?: ReactNode
}) {
  return (
    <aside
      className={clsx(
        'flex w-[244px] shrink-0 flex-col border-r border-border-1 bg-surface-1',
        position === 'fixed' ? 'fixed inset-y-0 left-0 z-40 overflow-y-auto' : 'h-dvh overflow-y-auto',
        className,
      )}
    >
      <div className="flex h-[76px] items-center gap-3 border-b border-border-1 px-5">
        <div className="flex size-8 shrink-0 items-center justify-center rounded-md bg-[#2d71d5] text-sm font-bold text-white">
          A
        </div>
        <div className="min-w-0">
          <p className="whitespace-nowrap text-[17px] font-bold tracking-tight text-text-primary">APT Analytics</p>
          <p className="whitespace-nowrap text-[11px] font-semibold tracking-[0.3px] text-text-tertiary">{subtitle}</p>
        </div>
      </div>

      {topExtra}

      <nav className="flex flex-col gap-0.5 px-2.5 py-4">
        <p className="px-2.5 pb-2 text-[11px] font-bold uppercase tracking-[1.3px] text-text-muted">{sectionLabel}</p>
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
                {item.icon(isActive)}
                {item.label}
              </>
            )}
          </NavLink>
        ))}
      </nav>

      <div className="flex flex-1 flex-col justify-end">{children}</div>
    </aside>
  )
}
