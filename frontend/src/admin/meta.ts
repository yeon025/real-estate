import type { DatasetGroup, JobKind } from './types'

export const JOB_KIND_META: Record<JobKind, { label: string; short: string; color: string }> = {
  sale: { label: '매매 실거래가', short: '매매', color: '#60A5FA' },
  rent: { label: '전월세 실거래가', short: '전월세', color: '#2DD4BF' },
  complex_list: { label: '단지 목록', short: '단지목록', color: '#FBBF24' },
  complex_info: { label: '단지 기본정보', short: '단지정보', color: '#F472B6' },
  official_price: { label: '공동주택 공시가격', short: '공시가격', color: '#A78BFA' },
  rematch: { label: '미매칭 거래 재매칭', short: '재매칭', color: '#94A3B8' },
  cleanup: { label: '매칭 안 된 데이터 정리', short: '정리', color: '#F87171' },
}

export const DATASET_GROUP_META: Record<DatasetGroup, { label: string; color: string }> = {
  sale: { label: '매매 실거래가', color: '#60A5FA' },
  rent: { label: '전월세 실거래가', color: '#2DD4BF' },
  complex: { label: '단지 정보', color: '#FBBF24' },
}
