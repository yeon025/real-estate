import { useEffect, useState } from 'react'
import { AdminShell } from '../components/AdminShell'
import { HistoryTable } from '../components/HistoryTable'
import { HistoryDetailModal } from '../components/HistoryDetailModal'
import { getJobs } from '../api/adminApi'
import type { JobSummary } from '../types'

export function HistoryPage() {
  const [selected, setSelected] = useState<number | null>(null)
  const [refreshToken, setRefreshToken] = useState(0)
  const [todayJobs, setTodayJobs] = useState<JobSummary[]>([])

  useEffect(() => {
    getJobs({ size: 100 }).then((res) => {
      const today = new Date().toDateString()
      setTodayJobs(res.items.filter((j) => new Date(j.requestedAt).toDateString() === today))
    })
  }, [refreshToken])

  const success = todayJobs.filter((j) => j.state === 'success').length
  const warning = todayJobs.filter((j) => j.state === 'warning').length
  const failed = todayJobs.filter((j) => j.state === 'failed').length

  return (
    <AdminShell title="수집 이력" description="모든 API 호출과 데이터베이스 반영 작업의 실행 내역을 조회합니다.">
      <div className="mb-2.5 grid grid-cols-2 max-md:[&>*:nth-child(odd)]:border-l-0 max-md:[&>*:nth-child(n+3)]:border-t md:grid-cols-4 rounded-lg border border-border-1 bg-surface-2">
        <div className="p-3.5">
          <span className="block text-[10px] text-[#6c788b]">오늘 실행</span>
          <strong className="mt-1 block text-[21px] font-semibold text-text-primary">{todayJobs.length}</strong>
        </div>
        <div className="border-l border-border-1 p-3.5">
          <span className="block text-[10px] text-[#6c788b]">성공</span>
          <strong className="mt-1 block text-[21px] font-semibold text-[#34d399]">{success}</strong>
          <small className="mt-1 block text-[10px] text-[#606b7d]">{todayJobs.length > 0 ? `${((success / todayJobs.length) * 100).toFixed(1)}%` : '-'}</small>
        </div>
        <div className="border-l border-border-1 p-3.5">
          <span className="block text-[10px] text-[#6c788b]">일부 실패</span>
          <strong className="mt-1 block text-[21px] font-semibold text-accent-amber">{warning}</strong>
        </div>
        <div className="border-l border-border-1 p-3.5">
          <span className="block text-[10px] text-[#6c788b]">실패</span>
          <strong className="mt-1 block text-[21px] font-semibold text-accent-red">{failed}</strong>
        </div>
      </div>

      <HistoryTable onSelect={setSelected} refreshToken={refreshToken} />

      {selected != null && (
        <HistoryDetailModal
          id={selected}
          close={() => setSelected(null)}
          onRetried={() => setRefreshToken((t) => t + 1)}
        />
      )}
    </AdminShell>
  )
}
