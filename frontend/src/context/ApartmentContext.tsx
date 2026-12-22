import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { useAuth } from '../auth'
import {
  addFavorite as apiAddFavorite,
  removeFavorite as apiRemoveFavorite,
  getFavorites,
  setActiveComplex,
} from '../api/endpoints'
import { getGuestActiveId, getGuestFavorites, setGuestActiveId, setGuestFavorites } from './guestFavorites'
import type { ApiComplex } from '../types'

export interface Apartment {
  id: string
  name: string
  dong: string
  units: string
  built: string
  saleType: string | null
}

function toApartment(c: ApiComplex): Apartment {
  return {
    id: c.id,
    name: c.name,
    dong: c.address ?? c.roadAddress ?? '',
    units: c.households != null ? `${c.households.toLocaleString()}세대` : '-',
    built: c.builtDate ? c.builtDate.slice(0, 4) : '-',
    saleType: c.saleType,
  }
}

interface ApartmentContextValue {
  apartments: Apartment[]
  loading: boolean
  selectedIndex: number
  selected: Apartment | null
  selectApartment: (index: number) => void
  addFavorite: (complex: ApiComplex) => Promise<void>
  removeFavorite: (complexId: string) => Promise<void>
  searchModal: boolean
  openSearchModal: () => void
  closeSearchModal: () => void
  logoutModalOpen: boolean
  openLogoutModal: () => void
  closeLogoutModal: () => void
}

const ApartmentContext = createContext<ApartmentContextValue | null>(null)

export function ApartmentProvider({ children }: { children: ReactNode }) {
  const { isAuthenticated, isGuest } = useAuth()
  const [complexes, setComplexes] = useState<ApiComplex[]>([])
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [searchModal, setSearchModal] = useState(false)
  const [logoutModalOpen, setLogoutModalOpen] = useState(false)

  // 게스트는 서버 즐겨찾기 대신 이 브라우저의 localStorage에서 읽어온다(네트워크 호출 없음).
  useEffect(() => {
    if (isGuest) {
      const items = getGuestFavorites()
      setComplexes(items)
      setSelectedId(getGuestActiveId() ?? items[0]?.id ?? null)
      setLoading(false)
      return
    }
    if (!isAuthenticated) {
      setComplexes([])
      setSelectedId(null)
      setLoading(false)
      return
    }
    setLoading(true)
    getFavorites()
      .then((res) => {
        setComplexes(res.items)
        setSelectedId(res.activeComplexId ?? res.items[0]?.id ?? null)
      })
      .finally(() => setLoading(false))
  }, [isAuthenticated, isGuest])

  const apartments = useMemo(() => complexes.map(toApartment), [complexes])
  const selectedIndex = apartments.findIndex((a) => a.id === selectedId)
  const selected = selectedIndex >= 0 ? apartments[selectedIndex] : null

  const selectApartment = useCallback(
    (index: number) => {
      const apt = apartments[index]
      if (!apt) return
      setSelectedId(apt.id)
      setSearchModal(false)
      if (isGuest) setGuestActiveId(apt.id)
      else void setActiveComplex(apt.id)
    },
    [apartments, isGuest],
  )

  const addFavorite = useCallback(
    async (complex: ApiComplex) => {
      if (isGuest) {
        setComplexes((prev) => {
          if (prev.some((c) => c.id === complex.id)) return prev
          const next = [...prev, complex]
          setGuestFavorites(next)
          return next
        })
        setSelectedId(complex.id)
        setSearchModal(false)
        setGuestActiveId(complex.id)
        return
      }
      const res = await apiAddFavorite(complex.id)
      setComplexes(res.items)
      setSelectedId(complex.id)
      setSearchModal(false)
      void setActiveComplex(complex.id)
    },
    [isGuest],
  )

  const removeFavorite = useCallback(
    async (complexId: string) => {
      if (isGuest) {
        setComplexes((prev) => {
          const next = prev.filter((c) => c.id !== complexId)
          setGuestFavorites(next)
          return next
        })
        setSelectedId((prev) => (prev === complexId ? null : prev))
        return
      }
      await apiRemoveFavorite(complexId)
      setComplexes((prev) => prev.filter((c) => c.id !== complexId))
      setSelectedId((prev) => (prev === complexId ? null : prev))
    },
    [isGuest],
  )

  // 선택돼 있던 관심 아파트가 삭제되면(또는 목록이 비어 있다가 채워지면) 남은 것 중 첫 번째를 자동 선택한다.
  useEffect(() => {
    if (selectedId === null && apartments.length > 0) {
      const fallbackId = apartments[0].id
      setSelectedId(fallbackId)
      if (isGuest) setGuestActiveId(fallbackId)
      else void setActiveComplex(fallbackId)
    }
  }, [selectedId, apartments, isGuest])

  const value: ApartmentContextValue = {
    apartments,
    loading,
    selectedIndex: selectedIndex >= 0 ? selectedIndex : 0,
    selected,
    selectApartment,
    addFavorite,
    removeFavorite,
    searchModal,
    openSearchModal: () => setSearchModal(true),
    closeSearchModal: () => setSearchModal(false),
    logoutModalOpen,
    openLogoutModal: () => setLogoutModalOpen(true),
    closeLogoutModal: () => setLogoutModalOpen(false),
  }

  return <ApartmentContext.Provider value={value}>{children}</ApartmentContext.Provider>
}

export function useApartment() {
  const ctx = useContext(ApartmentContext)
  if (!ctx) throw new Error('useApartment must be used within ApartmentProvider')
  return ctx
}
