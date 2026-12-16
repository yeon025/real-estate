import type { DealType } from '../types'

export const complex = {
  region: '서울 · 송파구 · 아파트',
  areas: ['59㎡', '74㎡', '84㎡', '114㎡'],
  selectedArea: '84㎡',
}

export const SERIES: Record<DealType, { label: string; color: string }> = {
  매매: { label: '매매', color: '#60A5FA' },
  전세: { label: '전세', color: '#2DD4BF' },
  월세: { label: '월세', color: '#FBBF24' },
}
