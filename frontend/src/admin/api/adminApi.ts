import { apiFetch } from '../../api/client'
import type { JobDetail, JobKind, JobState, JobSummary } from '../types'

export interface DatasetRangeStat {
  storedCount: number
  rangeFrom: string | null
  rangeTo: string | null
  lastCollectedAt: string | null
}

export interface DatasetCountStat {
  storedCount: number
  lastCollectedAt: string | null
}

export interface DatasetsResponse {
  sale: DatasetRangeStat
  rent: DatasetRangeStat
  complex: DatasetCountStat
}

export function getDatasets() {
  return apiFetch<DatasetsResponse>('/api/admin/datasets')
}

export function getJobs(params: { kind?: JobKind; state?: JobState; sgg?: string; page?: number; size?: number } = {}) {
  const q = new URLSearchParams()
  if (params.kind) q.set('kind', params.kind)
  if (params.state) q.set('state', params.state)
  if (params.sgg) q.set('sgg', params.sgg)
  q.set('page', String(params.page ?? 1))
  q.set('size', String(params.size ?? 20))
  return apiFetch<{ items: JobSummary[] }>(`/api/admin/jobs?${q.toString()}`)
}

export function getSaleCoverage(lawdCd: string) {
  return apiFetch<{ latestYm: string | null }>(`/api/admin/sale-coverage?lawd_cd=${encodeURIComponent(lawdCd)}`)
}

export function getRentCoverage(lawdCd: string) {
  return apiFetch<{ latestYm: string | null }>(`/api/admin/rent-coverage?lawd_cd=${encodeURIComponent(lawdCd)}`)
}

export function getJobDetail(jobId: number) {
  return apiFetch<JobDetail>(`/api/admin/jobs/${jobId}`)
}

export interface CollectCallResponse {
  jobId: number
  state: 'previewed' | 'failed'
  httpStatus: number | null
  requestedCount: number | null
  previewCount: number
  failedCount: number
  errorTitle: string | null
  errorDetail: string | null
  samplePreview: Record<string, unknown>[]
}

export function collectCall(kind: JobKind, params: Record<string, unknown>) {
  return apiFetch<CollectCallResponse>(`/api/admin/collect/${kind}/call`, {
    method: 'POST',
    body: JSON.stringify({ params }),
  })
}

export interface CollectApplyResponse {
  jobId: number
  state: string
  addedCount: number
  updatedCount: number
  failedCount: number
}

export function collectApply(jobId: number) {
  return apiFetch<CollectApplyResponse>('/api/admin/collect/apply', {
    method: 'POST',
    body: JSON.stringify({ jobId }),
  })
}

export interface ExternalApiStat {
  kind: JobKind
  totalCalls: number
  successCalls: number
  failedCalls: number
  avgLatencyMs: number | null
  lastCalledAt: string | null
}

export function getExternalApis() {
  return apiFetch<{ apis: ExternalApiStat[] }>('/api/admin/external-apis')
}

export interface ExternalApiTestResult {
  kind: JobKind
  ok: boolean
  httpStatus: number | null
  latencyMs: number
}

export function testExternalApi(kind: JobKind) {
  return apiFetch<ExternalApiTestResult>(`/api/admin/external-apis/${kind}/test`, { method: 'POST' })
}

export interface AdminProfile {
  id: number
  name: string
  email: string
  role: string
  createdAt: string
}

export function getAdminProfile() {
  return apiFetch<AdminProfile>('/api/admin/profile')
}

export interface NotificationSettings {
  failure: boolean
  complete: boolean
  weekly: boolean
}

export function getNotificationSettings() {
  return apiFetch<NotificationSettings>('/api/admin/notification-settings')
}

export function updateNotificationSettings(body: NotificationSettings) {
  return apiFetch<NotificationSettings>('/api/admin/notification-settings', {
    method: 'PATCH',
    body: JSON.stringify(body),
  })
}

export interface CoverageDataset {
  storedCount: number
  rangeFrom?: string
  rangeTo?: string
  lastCollectedAt: string | null
  unmatchedCount?: number
  lastJob?: { state: JobState; requestedAt: string }
}

export interface CoverageDistrict {
  sggCd: string
  sale?: CoverageDataset
  rent?: CoverageDataset
  complex?: CoverageDataset
}

export interface CoverageSummary {
  sidoPrefix: string
  toYm: string
  districts: CoverageDistrict[]
}

export function getCoverageSummary() {
  return apiFetch<CoverageSummary>('/api/admin/coverage/summary')
}

export interface CoverageMonth {
  ym: string
  count: number
  lastCollectedAt: string | null
}

export function getCoverageMonths(sggCd: string) {
  return apiFetch<{ sggCd: string; sale: CoverageMonth[]; rent: CoverageMonth[] }>(
    `/api/admin/coverage/${encodeURIComponent(sggCd)}/months`,
  )
}
