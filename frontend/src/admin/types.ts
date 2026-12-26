export type JobKind = 'sale' | 'rent' | 'complex_list' | 'complex_info' | 'official_price' | 'rematch' | 'cleanup'
export type DatasetGroup = 'sale' | 'rent' | 'complex'
export type JobState = 'success' | 'failed' | 'warning' | 'previewed'

export interface JobSummary {
  id: number
  kind: JobKind
  method: string
  state: JobState
  sggCd: string | null
  dealYmd: string | null
  httpStatus: number | null
  requestedCount: number | null
  addedCount: number | null
  updatedCount: number | null
  failedCount: number | null
  durationMs: number | null
  requestedAt: string
  respondedAt: string | null
}

export interface JobDetail extends JobSummary {
  requestParams: Record<string, unknown>
  errorTitle: string | null
  errorDetail: string | null
  rawResponse: string | null
}
