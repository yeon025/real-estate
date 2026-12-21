import { useState } from 'react'
import { Card } from '../ui/Card'

const SUGGESTIONS = [
  '최근 1년 매매가는 어떻게 변했어?',
  '최근 금리 변화가 이 단지 가격에 영향을 줬을까?',
  '이 단지에 영향을 줄 만한 부동산 정책이 있어?',
  '최근 2년 전세가율 추이를 매매가와 함께 보여줘',
]

export const QUESTION_MIN = 2
export const QUESTION_MAX = 500

interface Props {
  running: boolean
  onSubmit: (question: string) => void
  onCancel: () => void
  initialQuestion?: string
}

export function QuestionComposer({ running, onSubmit, onCancel }: Props) {
  const [text, setText] = useState('')
  const trimmed = text.trim()
  const valid = trimmed.length >= QUESTION_MIN && trimmed.length <= QUESTION_MAX

  const submit = () => {
    if (!running && valid) onSubmit(trimmed)
  }

  return (
    <Card className="p-4">
      <textarea
        value={text}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
            e.preventDefault()
            submit()
          }
        }}
        disabled={running}
        maxLength={QUESTION_MAX}
        rows={3}
        placeholder="이 단지에 대해 궁금한 점을 물어보세요. (Ctrl+Enter로 전송)"
        className="w-full resize-none rounded-md border border-border-1 bg-surface-1 p-3 text-[13px] text-text-primary placeholder:text-text-muted focus:border-accent-blue focus:outline-none disabled:opacity-60"
      />
      <div className="flex flex-col gap-3 pt-2.5 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex flex-wrap gap-1.5">
          {SUGGESTIONS.map((s) => (
            <button
              key={s}
              type="button"
              disabled={running}
              onClick={() => setText(s)}
              className="rounded-full border border-border-1 px-2.5 py-1 text-[11px] text-text-secondary hover:border-accent-blue hover:text-accent-blue disabled:opacity-50"
            >
              {s}
            </button>
          ))}
        </div>
        <div className="flex shrink-0 items-center justify-end gap-2">
          <span className="text-[11px] text-text-muted">
            {trimmed.length}/{QUESTION_MAX}
          </span>
          {running ? (
            <button
              type="button"
              onClick={onCancel}
              className="h-9 rounded-md border border-border-1 px-4 text-[12px] text-text-secondary hover:bg-surface-3"
            >
              중단
            </button>
          ) : (
            <button
              type="button"
              onClick={submit}
              disabled={!valid}
              className="h-9 rounded-md bg-accent-blue px-4 text-[12px] font-semibold text-[#0b1220] disabled:opacity-40"
            >
              분석
            </button>
          )}
        </div>
      </div>
    </Card>
  )
}
