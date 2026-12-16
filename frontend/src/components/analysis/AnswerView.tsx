import { useCallback, useState } from 'react'
import clsx from 'clsx'
import { Card } from '../ui/Card'
import { SourceChip } from './SourceChip'
import { SourceList } from './SourceList'
import { ToolLogPanel } from './ToolLogPanel'
import { VerdictBadge } from './VerdictBadge'
import { ReportView } from './ReportView'
import type { AnalysisClaim, AnalysisResponse } from '../../api/analysis'

function ClaimBlock({
  eyebrow,
  title,
  badge,
  tone,
  claims,
  onChip,
}: {
  eyebrow: string
  title: string
  badge?: string
  tone: string
  claims: AnalysisClaim[]
  onChip: (id: string) => void
}) {
  if (claims.length === 0) return null
  return (
    <Card className={clsx('border-l-2', tone)}>
      <div className="flex items-center gap-2 px-4 pt-3.5">
        <p className="text-[9px] font-bold tracking-[1.5px] text-text-muted">{eyebrow}</p>
        {badge && <span className="rounded border border-[#8b6d2a] px-1.5 py-px text-[10px] text-accent-amber">{badge}</span>}
      </div>
      <p className="px-4 pt-1 text-[15px] font-semibold text-text-primary">{title}</p>
      <ul className="flex flex-col gap-2 px-4 pb-4 pt-2.5">
        {claims.map((c, i) => (
          <li key={i} className="text-[13px] leading-[1.7] text-[#c8d0dc]">
            {c.text}
            {c.sourceIds.map((id) => (
              <SourceChip key={id} id={id} onClick={onChip} />
            ))}
          </li>
        ))}
      </ul>
    </Card>
  )
}

export function AnswerView({ result }: { result: AnalysisResponse }) {
  const [highlight, setHighlight] = useState<string | null>(null)

  const jumpToSource = useCallback((id: string) => {
    setHighlight(id)
    document.getElementById(`source-${id}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }, [])

  if (result.clarificationQuestion) {
    return (
      <Card className="border-l-2 border-l-accent-blue p-4">
        <p className="text-[9px] font-bold tracking-[1.5px] text-text-muted">추가 정보 필요</p>
        <p className="pt-2 text-[14px] leading-[1.7] text-text-primary">{result.clarificationQuestion}</p>
        <p className="pt-2 text-[11px] text-text-muted">질문을 보충해서 다시 분석해주세요.</p>
      </Card>
    )
  }

  return (
    <div className="flex flex-col gap-2.5">
      {result.meta.warnings.length > 0 && (
        <div className="rounded-lg border border-[#8b6d2a] bg-[#3e341a] px-4 py-3 text-[12px] text-accent-amber">
          {result.meta.warnings.map((w, i) => (
            <p key={i}>{w}</p>
          ))}
        </div>
      )}

      <Card className="p-4">
        <div className="flex items-center justify-between">
          <p className="text-[9px] font-bold tracking-[1.5px] text-text-muted">SUMMARY</p>
          {result.verdict && <VerdictBadge verdict={result.verdict} />}
        </div>
        <p className="pt-1.5 text-[16px] font-semibold leading-[1.6] text-text-primary">{result.summary}</p>
        {result.detail && <p className="whitespace-pre-line pt-3 text-[13px] leading-[1.8] text-[#c8d0dc]">{result.detail}</p>}
      </Card>

      {result.report && <ReportView report={result.report} />}

      <ClaimBlock
        eyebrow="CONFIRMED"
        title="확인된 사실"
        tone="border-l-accent-blue"
        claims={result.confirmedFacts}
        onChip={jumpToSource}
      />
      <ClaimBlock
        eyebrow="INTERPRETATION"
        title="분석·해석"
        badge="추정"
        tone="border-l-accent-amber"
        claims={result.possibleCauses}
        onChip={jumpToSource}
      />
      {result.unverified.length > 0 && (
        <Card className="border-l-2 border-l-[#4d5868]">
          <p className="px-4 pt-3.5 text-[9px] font-bold tracking-[1.5px] text-text-muted">UNVERIFIED</p>
          <p className="px-4 pt-1 text-[15px] font-semibold text-text-primary">확인할 수 없는 내용</p>
          <ul className="flex list-disc flex-col gap-2 pb-4 pl-8 pr-4 pt-2.5">
            {result.unverified.map((u, i) => (
              <li key={i} className="text-[13px] leading-[1.7] text-text-secondary">
                {u}
              </li>
            ))}
          </ul>
        </Card>
      )}

      <SourceList sources={result.sources} highlightId={highlight} />
      <ToolLogPanel tools={result.toolsUsed} meta={result.meta} />
    </div>
  )
}
