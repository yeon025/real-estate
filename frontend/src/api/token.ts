const TOKEN_KEY = 'apt-analytics-token'
// 게스트 모드 여부는 토큰과 달리 localStorage에 둔다 - 로그인 없이 둘러보다 탭을 닫아도 유지되도록.
const GUEST_KEY = 'apt-analytics-guest'

export function getToken(): string | null {
  return sessionStorage.getItem(TOKEN_KEY)
}

export function setToken(token: string) {
  sessionStorage.setItem(TOKEN_KEY, token)
}

export function clearToken() {
  sessionStorage.removeItem(TOKEN_KEY)
}

export function getGuestMode(): boolean {
  return localStorage.getItem(GUEST_KEY) === '1'
}

export function setGuestMode() {
  localStorage.setItem(GUEST_KEY, '1')
}

export function clearGuestMode() {
  localStorage.removeItem(GUEST_KEY)
}
