import { apiFetch } from './client'
import type {
  ApiComplex,
  ApiMonthlyPoint,
  ApiOfficialPriceHistoryPoint,
  ApiOfficialPriceUnit,
  ApiPreferredUnit,
  ApiStats,
  ApiTransaction,
  DealType,
} from '../types'

export interface MeResponse {
  id: number
  name: string
  email: string
  role: 'user' | 'admin'
  lastActiveComplex: string | null
}

export interface GoogleLoginResponse {
  authorizationUrl: string
  state: string
}

export function getGoogleLoginUrl() {
  return apiFetch<GoogleLoginResponse>('/api/auth/google/login')
}

export function getMe() {
  return apiFetch<MeResponse>('/api/auth/me')
}

export interface FavoritesResponse {
  count: number
  items: ApiComplex[]
  activeComplexId: string | null
}

export function searchComplexes(q: string, limit = 20) {
  return apiFetch<{ items: ApiComplex[] }>(`/api/complexes/search?q=${encodeURIComponent(q)}&limit=${limit}`)
}

// 관리자 '데이터 수집' 화면에서 지역(구/군 또는 시/도 전체)으로 이미 수집된 단지를 찾을 때 쓴다.
export function searchComplexesByRegion(params: {
  sigunguCode?: string
  sigunguPrefix?: string
  missingInfo?: boolean
  limit?: number
}) {
  const qs = new URLSearchParams()
  if (params.sigunguCode) qs.set('sigungu_code', params.sigunguCode)
  if (params.sigunguPrefix) qs.set('sigungu_prefix', params.sigunguPrefix)
  if (params.missingInfo) qs.set('missing_info', 'true')
  qs.set('limit', String(params.limit ?? 500))
  return apiFetch<{ items: ApiComplex[] }>(`/api/complexes/search?${qs.toString()}`)
}

export function getFavorites() {
  return apiFetch<FavoritesResponse>('/api/complexes/favorites')
}

export function addFavorite(complexId: string) {
  return apiFetch<FavoritesResponse>('/api/complexes/favorites', {
    method: 'POST',
    body: JSON.stringify({ complexId }),
  })
}

export function removeFavorite(complexId: string) {
  return apiFetch<void>(`/api/complexes/favorites/${complexId}`, { method: 'DELETE' })
}

export function setActiveComplex(complexId: string) {
  return apiFetch<{ activeComplexId: string }>('/api/session/active-complex', {
    method: 'PATCH',
    body: JSON.stringify({ complexId }),
  })
}

export interface TransactionFilters {
  area?: number | null
  period?: string
  sort?: string
}

function filterQueryString(filters?: TransactionFilters) {
  const qs = new URLSearchParams()
  if (filters?.area != null) qs.set('area', String(filters.area))
  if (filters?.period) qs.set('period', filters.period)
  if (filters?.sort) qs.set('sort', filters.sort)
  const s = qs.toString()
  return s ? `&${s}` : ''
}

export function getTransactions(complexId: string, dealType: DealType, page = 1, size = 20, filters?: TransactionFilters) {
  return apiFetch<{ items: ApiTransaction[]; page: number; size: number; total: number }>(
    `/api/complexes/${complexId}/transactions?deal_type=${encodeURIComponent(dealType)}&page=${page}&size=${size}${filterQueryString(filters)}`,
  )
}

export function getAreas(complexId: string) {
  return apiFetch<{ areas: number[] }>(`/api/complexes/${complexId}/areas`)
}

export type RentMetric = 'deposit' | 'rent'

export function getStats(complexId: string, dealType: DealType, filters?: TransactionFilters, metric?: RentMetric) {
  const metricQs = metric ? `&metric=${metric}` : ''
  return apiFetch<ApiStats>(
    `/api/complexes/${complexId}/stats?deal_type=${encodeURIComponent(dealType)}${metricQs}${filterQueryString(filters)}`,
  )
}

export function getMonthly(complexId: string, dealType: DealType, filters?: TransactionFilters, metric?: RentMetric) {
  const metricQs = metric ? `&metric=${metric}` : ''
  return apiFetch<{ dealType: DealType; points: ApiMonthlyPoint[] }>(
    `/api/complexes/${complexId}/monthly?deal_type=${encodeURIComponent(dealType)}${metricQs}${filterQueryString(filters)}`,
  )
}

// 공시가격은 DB에 저장하지 않고 브이월드 API를 그때그때 호출한다 - 동/호 목록을 먼저 받고,
// 선택한 동/호의 연도별 내역은 별도로 받는다(한 번에 다 받기엔 단지 전체 데이터가 너무 큼).
export function getOfficialPriceUnits(complexId: string) {
  return apiFetch<{ year: number | null; units: ApiOfficialPriceUnit[] }>(
    `/api/complexes/${complexId}/official-price/units`,
  )
}

export function getOfficialPriceHistory(complexId: string, dong: string, ho: string) {
  return apiFetch<{ history: ApiOfficialPriceHistoryPoint[] }>(
    `/api/complexes/${complexId}/official-price/history?dong=${encodeURIComponent(dong)}&ho=${encodeURIComponent(ho)}`,
  )
}

// 선호 동/호 저장 - 공시가격 분석 화면에 다시 들어와도 같은 동/호가 바로 보이도록.
export function getPreferredUnit(complexId: string) {
  return apiFetch<ApiPreferredUnit>(`/api/complexes/${complexId}/official-price/preferred-unit`)
}

export function savePreferredUnit(complexId: string, dong: string, ho: string) {
  return apiFetch<ApiPreferredUnit>(`/api/complexes/${complexId}/official-price/preferred-unit`, {
    method: 'PUT',
    body: JSON.stringify({ dongNm: dong, hoNm: ho }),
  })
}
