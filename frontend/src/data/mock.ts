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

export const marketSignal = {
  score: 68,
  level: '중립',
  items: [
    { label: '최근 3개월 상승률', value: '+4.23%', tone: 'danger' as const },
    { label: '전세가율', value: '51.88%', tone: 'neutral' as const },
    { label: '연간 거래 회전율', value: '12.4%', tone: 'neutral' as const },
    { label: '최근 1년 최고가', value: '17억 2,500만', tone: 'neutral' as const },
    { label: '현재 최고가 대비', value: '0.00%', tone: 'danger' as const },
  ],
  note: {
    title: '가격 모멘텀 양호',
    body: '최근 3개월 연속 거래 가격이 상승 중이며, 거래량도 3개월 평균 대비 18% 증가했습니다.',
  },
}
