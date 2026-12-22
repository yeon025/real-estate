import type { CoverageDataset, CoverageDistrict } from './api/adminApi'
import type { DatasetGroup } from './types'

export type CoverageMetric = 'count' | 'freshness'

export const METRIC_LABEL: Record<CoverageMetric, string> = {
  count: '저장 건수',
  freshness: '최신성',
}

export function datasetOf(d: CoverageDistrict | undefined, group: DatasetGroup): CoverageDataset | undefined {
  return d?.[group]
}

/** 'YYYYMM' → 'YYYY.MM' */
export function formatYm(ym: string | null | undefined): string {
  return ym && ym.length === 6 ? `${ym.slice(0, 4)}.${ym.slice(4)}` : '-'
}

export function nextYm(ym: string): string {
  const y = Number(ym.slice(0, 4))
  const m = Number(ym.slice(4))
  return m === 12 ? `${y + 1}01` : `${y}${String(m + 1).padStart(2, '0')}`
}

export function daysSince(iso: string | null | undefined, now = Date.now()): number | null {
  if (!iso) return null
  const t = new Date(iso).getTime()
  return Number.isNaN(t) ? null : Math.floor((now - t) / 86_400_000)
}

export const FRESHNESS_BUCKETS = [
  { max: 7, label: '7일 이내', t: 1 },
  { max: 30, label: '30일 이내', t: 0.7 },
  { max: 90, label: '90일 이내', t: 0.45 },
  { max: Infinity, label: '90일 초과', t: 0.22 },
]

export interface CellStyle {
  /** 데이터가 없는 구(빗금 표시) */
  empty: boolean
  /** 0~1, 색 진하기 */
  t: number
}

/** 구 하나를 지도에서 어떤 진하기로 칠할지. 데이터가 없으면 empty. */
export function cellStyle(
  d: CoverageDistrict | undefined,
  group: DatasetGroup,
  metric: CoverageMetric,
  maxCount: number,
): CellStyle {
  const ds = datasetOf(d, group)
  if (!ds || ds.storedCount === 0) return { empty: true, t: 0 }
  if (metric === 'count') return { empty: false, t: 0.2 + 0.8 * Math.sqrt(ds.storedCount / Math.max(maxCount, 1)) }
  const days = daysSince(ds.lastCollectedAt)
  const bucket = FRESHNESS_BUCKETS.find((b) => days == null || days <= b.max) ?? FRESHNESS_BUCKETS[3]
  return { empty: false, t: days == null ? 0.22 : bucket.t }
}
