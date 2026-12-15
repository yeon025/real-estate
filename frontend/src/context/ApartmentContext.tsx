import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { useAuth } from '../auth'
import {
  addFavorite as apiAddFavorite,
  removeFavorite as apiRemoveFavorite,
  getFavorites,
  setActiveComplex,
} from '../api/endpoints'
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
  addFavorite: (complexId: string) => Promise<void>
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
  const { isAuthenticated } = useAuth()
  const [apartments, setApartments] = useState<Apartment[]>([])
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [searchModal, setSearchModal] = useState(false)
  const [logoutModalOpen, setLogoutModalOpen] = useState(false)

  useEffect(() => {
    if (!isAuthenticated) {
      setApartments([])
      setSelectedId(null)
      setLoading(false)
      return
    }
    setLoading(true)
    getFavorites()
      .then((res) => {
        setApartments(res.items.map(toApartment))
        setSelectedId(res.activeComplexId ?? res.items[0]?.id ?? null)
      })
      .finally(() => setLoading(false))
  }, [isAuthenticated])

  const selectedIndex = apartments.findIndex((a) => a.id === selectedId)
  const selected = selectedIndex >= 0 ? apartments[selectedIndex] : null

  const selectApartment = useCallback(
    (index: number) => {
      const apt = apartments[index]
      if (!apt) return
      setSelectedId(apt.id)
      setSearchModal(false)
      void setActiveComplex(apt.id)
    },
    [apartments],
  )

  const addFavorite = useCallback(async (complexId: string) => {
    const res = await apiAddFavorite(complexId)
    setApartments(res.items.map(toApartment))
    setSelectedId(complexId)
    setSearchModal(false)
    void setActiveComplex(complexId)
  }, [])

  const removeFavorite = useCallback(async (complexId: string) => {
    await apiRemoveFavorite(complexId)
    setApartments((prev) => prev.filter((a) => a.id !== complexId))
    setSelectedId((prev) => (prev === complexId ? null : prev))
  }, [])

  // 선택돼 있던 관심 아파트가 삭제되면(또는 목록이 비어 있다가 채워지면) 남은 것 중 첫 번째를 자동 선택한다.
  useEffect(() => {
    if (selectedId === null && apartments.length > 0) {
      const fallbackId = apartments[0].id
      setSelectedId(fallbackId)
      void setActiveComplex(fallbackId)
    }
  }, [selectedId, apartments])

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
