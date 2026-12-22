// 게스트(비로그인)의 관심 아파트/활성 단지는 서버에 저장하지 않고 이 브라우저에만 남긴다.
import type { ApiComplex } from '../types'

const FAVORITES_KEY = 'apt-analytics-guest-favorites'
const ACTIVE_KEY = 'apt-analytics-guest-active'

export function getGuestFavorites(): ApiComplex[] {
  try {
    const raw = localStorage.getItem(FAVORITES_KEY)
    return raw ? (JSON.parse(raw) as ApiComplex[]) : []
  } catch {
    return []
  }
}

export function setGuestFavorites(items: ApiComplex[]) {
  localStorage.setItem(FAVORITES_KEY, JSON.stringify(items))
}

export function getGuestActiveId(): string | null {
  return localStorage.getItem(ACTIVE_KEY)
}

export function setGuestActiveId(complexId: string | null) {
  if (complexId) localStorage.setItem(ACTIVE_KEY, complexId)
  else localStorage.removeItem(ACTIVE_KEY)
}
