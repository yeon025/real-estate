import { apiFetch } from './client'

export interface AnalysisClaim {
  text: string
  sourceIds: string[]
}

export interface AnalysisSource {
  id: string
  type: 'internal' | 'news' | 'policy' | 'economic'
  title: string
  date: string | null
  publisher: string | null
  url: string | null
  effectiveDate?: string | null
}

export interface AnalysisToolRun {
  name: string
  args: Record<string, unknown>
  status: string
  durationMs: number
  note: string | null
}

/** 값의 표시 형식. won=만원 단위 숫자, pct=부호 있는 %, pct_plain=부호 없는 %, rate=금리(%), pp=%p 변화, count=건수. */
export type ValueFormat = 'won' | 'pct' | 'pct_plain' | 'rate' | 'pp' | 'count' | 'text' | 'date' | 'floor' | 'area'

export interface StatItem {
  label: string
  value: number | string | null
  format: ValueFormat
  sub: string | null
  tone: 'up' | 'down' | null
  badge: string | null
}

export interface ChartPoint {
  x: string
  y: number | null
  low: boolean
  count: number | null
}

export interface ChartSeries {
  key: string
  label: string
  kind: 'line' | 'bar'
  axis: 'left' | 'right'
  color: 'blue' | 'teal' | 'amber' | 'purple' | 'gray'
  points: ChartPoint[]
}

export interface TableColumn {
  key: string
  label: string
  format: ValueFormat
  align?: 'right'
}

interface BlockBase {
  id: string
  title: string
  purpose: string
  width: 'full' | 'half'
}

export interface StatsBlock extends BlockBase {
  type: 'stats'
  items: StatItem[]
}

export interface ChartBlock extends BlockBase {
  type: 'chart'
  subtitle: string | null
  footnote: string | null
  badge: string | null
  y_axes: { left: { format: ValueFormat }; right?: { format: ValueFormat } }
  series: ChartSeries[]
  reference_lines: { y: number; label: string; axis: 'left' | 'right' }[]
}

export interface TableBlock extends BlockBase {
  type: 'table'
  subtitle: string | null
  footnote: string | null
  columns: TableColumn[]
  rows: Record<string, unknown>[]
}

export interface NotesBlock extends BlockBase {
  type: 'notes'
  items: string[]
}

export type ReportBlock = StatsBlock | ChartBlock | TableBlock | NotesBlock

/** 서버가 Tool 결과에서 코드로 만든 리포트. 블록 목록은 질문(실행된 Tool)에 따라 달라진다. */
export interface Report {
  version: number
  header: string | null
  blocks: ReportBlock[]
}

export interface AnalysisResponse {
  question: string
  complexId: string
  complexName: string
  summary: string
  detail: string
  confirmedFacts: AnalysisClaim[]
  possibleCauses: AnalysisClaim[]
  unverified: string[]
  clarificationQuestion: string | null
  verdict: string | null
  report: Report | null
  sources: AnalysisSource[]
  toolsUsed: AnalysisToolRun[]
  meta: {
    llmCalls: number
    toolCalls: number
    followupCalls: number
    elapsedMs: number
    warnings: string[]
    supplemented: string[]
  }
}

export function requestAnalysis(complexId: string, question: string, signal?: AbortSignal) {
  return apiFetch<AnalysisResponse>('/api/analysis', {
    method: 'POST',
    body: JSON.stringify({ complexId, question }),
    signal,
  })
}
