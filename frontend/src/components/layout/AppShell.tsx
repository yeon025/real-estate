import type { ReactNode } from 'react'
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

  return (
    <div className="flex h-screen bg-surface-0 text-text-primary">
      <Sidebar />
      <div className="flex min-w-0 flex-1 flex-col">
        <Header />
        <main className="flex-1 overflow-y-auto px-6 pb-10 pt-4">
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
