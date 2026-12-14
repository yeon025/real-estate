/** 서버가 내려주는 숫자(만원 단위)를 "17억 2,500만" 형태의 한국어 금액 문자열로 바꾼다. */
export function formatWon(manwon: number | null | undefined): string {
  if (manwon == null) return '-'
  const sign = manwon < 0 ? '-' : ''
  const abs = Math.round(Math.abs(manwon))
  const eok = Math.floor(abs / 10000)
  const man = abs % 10000

  if (eok > 0 && man > 0) return `${sign}${eok}억 ${man.toLocaleString()}만`
  if (eok > 0) return `${sign}${eok}억`
  return `${sign}${man.toLocaleString()}만`
}

export function formatArea(area: number | null | undefined): string {
  return area != null ? `${area}㎡` : '-'
}

export function formatFloor(floor: number | null | undefined): string {
  return floor != null ? `${floor}층` : '-'
}

export function formatDate(isoDate: string): string {
  return isoDate.replace(/-/g, '.')
}
