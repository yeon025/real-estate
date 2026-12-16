import { useEffect, useState } from 'react'
import { Card } from '../ui/Card'

/** 분석 진행 표시. 나중에 실시간 타임라인으로 교체할 자리. */
export function RunStatus() {
  const [sec, setSec] = useState(0)
  useEffect(() => {
    const t = window.setInterval(() => setSec((s) => s + 1), 1000)
    return () => window.clearInterval(t)
  }, [])
  return (
    <Card className="flex items-center gap-3 p-4">
      <span className="size-4 animate-spin rounded-full border-2 border-border-1 border-t-accent-blue" />
      <p className="text-[13px] text-text-secondary">
        분석 중입니다... 자료를 조회하고 답변을 작성하는 데 최대 2분이 걸릴 수 있습니다.
      </p>
      <span className="ml-auto text-[12px] tabular-nums text-text-muted">{sec}초</span>
    </Card>
  )
}
