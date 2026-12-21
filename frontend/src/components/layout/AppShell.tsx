import { useEffect, useState, type ReactNode } from 'react'
import { useLocation } from 'react-router-dom'
import clsx from 'clsx'
import { Sidebar } from './Sidebar'
import { Header } from './Header'
import { SearchModal } from '../modals/SearchModal'
import { LogoutModal } from '../modals/LogoutModal'
import { Icon } from '../ui/Icon'
import { useApartment } from '../../context/ApartmentContext'

function CenteredNotice({ children }: { children: ReactNode }) {
  return (
    <div className="flex flex-1 items-center justify-center pt-20 text-[12px] text-text-tertiary">{children}</div>
  )
}

function EmptyFavorites() {
  const { openSearchModal } = useApartment()
  return (
    <CenteredNotice>
      <div className="flex flex-col items-center gap-3">
        <p>아직 등록된 관심 단지가 없습니다.</p>
        <button
          type="button"
          onClick={() => openSearchModal()}
          className="flex items-center gap-1.5 rounded-md border border-dashed border-[#344052] px-3.5 py-2 text-[12px] text-text-secondary hover:border-accent-blue hover:text-accent-blue"
        >
          <Icon name="plus" size={16} />
          관심 아파트 추가
        </button>
      </div>
    </CenteredNotice>
  )
}

export function AppShell({ children }: { children: ReactNode }) {
  const { loading, apartments } = useApartment()
  const [drawerOpen, setDrawerOpen] = useState(false)
  const { pathname } = useLocation()

  // 모바일 드로어: 페이지가 바뀌면 닫는다.
  useEffect(() => {
    setDrawerOpen(false)
  }, [pathname])

  return (
    <div className="flex h-dvh bg-surface-0 text-text-primary">
      {drawerOpen && (
        <div className="fixed inset-0 z-30 bg-black/55 md:hidden" onClick={() => setDrawerOpen(false)} aria-hidden="true" />
      )}
      {/* md 미만: 왼쪽에서 밀려 나오는 드로어 / md 이상: 기존처럼 고정 사이드바 */}
      <div
        className={clsx(
          'fixed inset-y-0 left-0 z-40 max-w-[86vw] transition-transform duration-200 md:static md:z-auto md:max-w-none md:translate-x-0 md:transition-none',
          drawerOpen ? 'translate-x-0' : '-translate-x-full',
        )}
        onClick={(e) => {
          // 메뉴 이동, 단지 선택, 모달을 여는 버튼을 누르면 드로어를 닫는다.
          if ((e.target as HTMLElement).closest('a, [data-close-drawer]')) setDrawerOpen(false)
        }}
      >
        <Sidebar />
      </div>
      <div className="scroll-hover min-h-0 min-w-0 flex-1 overflow-y-auto">
        <Header onMenuClick={() => setDrawerOpen(true)} />
        <main className="px-4 pb-10 pt-4 md:px-6">
          {loading ? (
            <CenteredNotice>불러오는 중입니다...</CenteredNotice>
          ) : apartments.length === 0 ? (
            <EmptyFavorites />
          ) : (
            <div className="mx-auto flex max-w-[1450px] flex-col gap-2.5 pt-2">{children}</div>
          )}
        </main>
      </div>
      <SearchModal />
      <LogoutModal />
    </div>
  )
}
