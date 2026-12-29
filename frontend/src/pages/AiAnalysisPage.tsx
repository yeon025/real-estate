import { useCallback, useEffect, useRef, useState } from 'react'
import { AppShell } from '../components/layout/AppShell'
import { useApartment } from '../context/ApartmentContext'
import { ApiError } from '../api/client'
import { requestAnalysis, type AnalysisResponse } from '../api/analysis'
import { QuestionComposer } from '../components/analysis/QuestionComposer'
import { RunStatus } from '../components/analysis/RunStatus'
import { AnswerView } from '../components/analysis/AnswerView'
import { ErrorBanner, errorMessage } from '../components/analysis/ErrorBanner'

export function AiAnalysisPage() {
  const { selected } = useApartment()
  const selectedId = selected?.id ?? null
  const [running, setRunning] = useState(false)
  const [result, setResult] = useState<AnalysisResponse | null>(null)
  const [error, setError] = useState<{ message: string; code?: string } | null>(null)
  const abortRef = useRef<AbortController | null>(null)

  const cancel = useCallback(() => {
    abortRef.current?.abort()
    abortRef.current = null
    setRunning(false)
  }, [])

  // 단지를 바꾸거나 페이지를 떠나면 진행 중인 요청을 취소하고 이전 결과를 지운다.
  useEffect(() => {
    setResult(null)
    setError(null)
    return () => {
      abortRef.current?.abort()
      abortRef.current = null
      setRunning(false)
    }
  }, [selectedId])

  const submit = async (question: string) => {
    if (!selectedId || running) return
    const controller = new AbortController()
    abortRef.current = controller
    setRunning(true)
    setResult(null)
    setError(null)
    try {
      const res = await requestAnalysis(selectedId, question, controller.signal)
      if (controller.signal.aborted) return
      setResult(res)
    } catch (e) {
      if (controller.signal.aborted) return
      if (e instanceof ApiError) setError({ message: errorMessage(e.code, e.message), code: e.code })
      else setError({ message: '분석 요청에 실패했습니다. 네트워크 상태를 확인해주세요.' })
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null
        setRunning(false)
      }
    }
  }

  if (!selected) return <AppShell>{null}</AppShell>

  return (
    <AppShell>
      <div className="pt-1">
        <h1 className="pt-2 text-[24px] font-semibold tracking-tight text-text-primary">AI 분석</h1>
        <p className="pt-1.5 text-[12px] text-text-secondary">
          {selected.name}에 대해 질문하면 실거래 데이터와 금리·뉴스·정책 자료를 조회해 근거와 함께 답변합니다.
          결과는 저장되지 않으며 새로고침하면 사라집니다.
        </p>
      </div>

      <QuestionComposer running={running} onSubmit={(q) => void submit(q)} onCancel={cancel} />

      {running && <RunStatus />}
      {error && <ErrorBanner message={error.message} code={error.code} />}
      {result && <AnswerView result={result} onFollowUp={(q) => void submit(q)} />}
    </AppShell>
  )
}
