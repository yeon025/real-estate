import { useCallback, useState } from 'react'
import clsx from 'clsx'
import { Card } from '../ui/Card'
import { SourceChip } from './SourceChip'
import { SourceList } from './SourceList'
import { ToolLogPanel } from './ToolLogPanel'
import { VerdictBadge } from './VerdictBadge'
import { ReportView } from './ReportView'
import { QUESTION_MAX } from './QuestionComposer'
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

// 백엔드는 대화를 저장하지 않으므로, 원래 질문에 답을 덧붙인 하나의 질문으로 다시 분석한다.
// 되물은 문장은 넣지 않는다 - 그 안의 단어 때문에 백엔드 보충 조회가 불필요하게 실행될 수 있다.
function ClarificationCard({
  question,
  clarification,
  onFollowUp,
}: {
  question: string
  clarification: string
  onFollowUp: (question: string) => void
}) {
  const [answer, setAnswer] = useState('')
  const trimmed = answer.trim()
  const combine = (a: string) => `${question} (추가 정보: ${a})`
  const maxLength = QUESTION_MAX - combine('').length

  return (
    <Card className="border-l-2 border-l-accent-blue p-4">
      <p className="text-[9px] font-bold tracking-[1.5px] text-text-muted">추가 정보 필요</p>
      <p className="pt-2 text-[14px] leading-[1.7] text-text-primary">{clarification}</p>
      {maxLength > 0 ? (
        <form
          className="flex gap-2 pt-3"
          onSubmit={(e) => {
            e.preventDefault()
            if (trimmed) onFollowUp(combine(trimmed))
          }}
        >
          <input
            value={answer}
            onChange={(e) => setAnswer(e.target.value)}
            maxLength={maxLength}
            aria-label="추가 정보"
            placeholder="기간이나 항목을 구체적으로 적어주세요. (예: 최근 1년 매매가)"
            className="h-9 min-w-0 flex-1 rounded-md border border-border-1 bg-surface-1 px-3 text-[13px] text-text-primary placeholder:text-text-muted focus:border-accent-blue focus:outline-none"
          />
          <button
            type="submit"
            disabled={!trimmed}
            className="h-9 shrink-0 rounded-md bg-accent-blue px-4 text-[12px] font-semibold text-[#0b1220] disabled:opacity-40"
          >
            이어서 분석
          </button>
        </form>
      ) : (
        <p className="pt-2 text-[11px] text-text-muted">질문이 길어 덧붙일 수 없습니다. 질문을 줄여 다시 분석해주세요.</p>
      )}
    </Card>
  )
}

export function AnswerView({
  result,
  onFollowUp,
}: {
  result: AnalysisResponse
  onFollowUp: (question: string) => void
}) {
  const [highlight, setHighlight] = useState<string | null>(null)

  const jumpToSource = useCallback((id: string) => {
    setHighlight(id)
    document.getElementById(`source-${id}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }, [])

  if (result.clarificationQuestion) {
    return (
      <ClarificationCard
        question={result.question}
        clarification={result.clarificationQuestion}
        onFollowUp={onFollowUp}
      />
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
