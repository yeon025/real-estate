import { Card } from '../ui/Card'
import type { AnalysisResponse } from '../../api/analysis'

const TOOL_LABEL: Record<string, string> = {
  get_sale_data: '매매 실거래 조회',
  get_rent_data: '전월세 실거래 조회',
  get_price_statistics: '기간 비교 통계',
  get_official_price: '공시가격 조회',
  search_news: '뉴스 검색',
  search_policy: '정책 검색',
  get_economic_data: '경제지표 조회',
}

const STATUS_LABEL: Record<string, string> = {
  ok: '성공',
  no_data: '데이터 없음',
  error: '오류',
  timeout: '시간 초과',
  invalid_args: '잘못된 인자',
}

function statusLabel(status: string) {
  if (status.startsWith('skipped')) return '건너뜀'
  return STATUS_LABEL[status] ?? status
}

export function ToolLogPanel({ tools, meta }: Pick<AnalysisResponse, 'meta'> & { tools: AnalysisResponse['toolsUsed'] }) {
  return (
    <Card>
      <details>
        <summary className="cursor-pointer select-none px-4 py-3 text-[12px] text-text-secondary">
          실행 내역 보기 (조회 {meta.toolCalls}회 · 추가 조사 {meta.followupCalls}회 · {(meta.elapsedMs / 1000).toFixed(1)}초)
        </summary>
        <ul className="divide-y divide-border-2 border-t border-border-2">
          {tools.map((t, i) => (
            <li key={i} className="px-4 py-2.5 text-[11px]">
              <div className="flex items-center justify-between">
                <span className="text-text-primary">{TOOL_LABEL[t.name] ?? t.name}</span>
                <span className="text-text-muted">
                  {statusLabel(t.status)} · {(t.durationMs / 1000).toFixed(1)}초
                </span>
              </div>
              <p className="break-all pt-1 text-text-muted">{JSON.stringify(t.args)}</p>
              {t.note && <p className="pt-1 text-text-secondary">{t.note}</p>}
            </li>
          ))}
        </ul>
      </details>
    </Card>
  )
}
