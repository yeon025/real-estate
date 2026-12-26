import { useEffect, useState } from 'react'
import clsx from 'clsx'
import { AdminIcon } from './AdminIcon'
import { AdminPanel, AdminPanelHead } from './AdminPanel'
import { StateBadge } from './StateBadge'
import { getJobs } from '../api/adminApi'
import { formatCount, formatDateTime, formatDuration } from '../format'
import { formatYm } from '../coverage'
import { JOB_KIND_META } from '../meta'
import { findDistrictLabel } from '../regionCodes'
import type { JobKind, JobState, JobSummary } from '../types'

export function HistoryTable({
  compact = false,
  onSelect,
  refreshToken = 0,
}: {
  compact?: boolean
  onSelect?: (id: number) => void
  refreshToken?: number
}) {
  const [kind, setKind] = useState<JobKind | 'all'>('all')
  const [state, setState] = useState<JobState | 'all'>('all')
  const [jobs, setJobs] = useState<JobSummary[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    getJobs({
      kind: kind === 'all' ? undefined : kind,
      state: state === 'all' ? undefined : state,
      size: compact ? 6 : 50,
    })
      .then((res) => {
        if (!cancelled) setJobs(res.items)
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [kind, state, compact, refreshToken])

  return (
    <AdminPanel className="overflow-hidden">
      <AdminPanelHead
        eyebrow="COLLECTION LOG"
        title={compact ? '최근 수집 이력' : '전체 수집 이력'}
        right={
          !compact && (
            <div className="flex gap-1.5">
              <select
                value={kind}
                onChange={(e) => setKind(e.target.value as JobKind | 'all')}
                className="h-[29px] min-w-[113px] rounded border border-border-4 bg-surface-3 px-2 text-[11px] text-[#a0aabc] outline-none"
              >
                <option value="all">전체 데이터</option>
                {(Object.keys(JOB_KIND_META) as JobKind[])
                  .filter((k) => k !== 'official_price')
                  .map((k) => (
                    <option key={k} value={k}>
                      {JOB_KIND_META[k].label}
                    </option>
                  ))}
              </select>
              <select
                value={state}
                onChange={(e) => setState(e.target.value as JobState | 'all')}
                className="h-[29px] min-w-[113px] rounded border border-border-4 bg-surface-3 px-2 text-[11px] text-[#a0aabc] outline-none"
              >
                <option value="all">전체 결과</option>
                <option value="success">성공</option>
                <option value="warning">일부 실패</option>
                <option value="failed">실패</option>
                <option value="previewed">미반영</option>
              </select>
            </div>
          )
        }
      />
      <div className="scroll-hover overflow-x-auto">
        <table className="w-full min-w-[1040px] border-collapse text-[11px]">
          <thead>
            <tr>
              {!compact && <th className="whitespace-nowrap bg-[#111721] px-[16px] py-2.5 text-left text-[10px] font-semibold text-[#5d697b]">실행 ID</th>}
              <th className="whitespace-nowrap bg-[#111721] px-[16px] py-2.5 text-left text-[10px] font-semibold text-[#5d697b]">실행 시각</th>
              <th className="whitespace-nowrap bg-[#111721] px-[16px] py-2.5 text-left text-[10px] font-semibold text-[#5d697b]">데이터 종류</th>
              <th className="whitespace-nowrap bg-[#111721] px-[16px] py-2.5 text-left text-[10px] font-semibold text-[#5d697b]">대상 지역·월</th>
              <th className="whitespace-nowrap bg-[#111721] px-[16px] py-2.5 text-left text-[10px] font-semibold text-[#5d697b]">수집 방식</th>
              <th className="whitespace-nowrap bg-[#111721] px-[16px] py-2.5 text-left text-[10px] font-semibold text-[#5d697b]">요청</th>
              <th className="whitespace-nowrap bg-[#111721] px-[16px] py-2.5 text-left text-[10px] font-semibold text-[#5d697b]">신규 저장</th>
              <th className="whitespace-nowrap bg-[#111721] px-[16px] py-2.5 text-left text-[10px] font-semibold text-[#5d697b]">중복 확인</th>
              {!compact && <th className="whitespace-nowrap bg-[#111721] px-[16px] py-2.5 text-left text-[10px] font-semibold text-[#5d697b]">실패</th>}
              <th className="whitespace-nowrap bg-[#111721] px-[16px] py-2.5 text-left text-[10px] font-semibold text-[#5d697b]">소요 시간</th>
              <th className="whitespace-nowrap bg-[#111721] px-[16px] py-2.5 text-left text-[10px] font-semibold text-[#5d697b]">실행 상태</th>
              <th className="bg-[#111721]" />
            </tr>
          </thead>
          <tbody>
            {!loading && jobs.length === 0 && (
              <tr>
                <td colSpan={compact ? 10 : 12} className="h-[88px] border-t border-[#222a35] text-center text-[#5f6a7c]">
                  수집 이력이 없습니다.
                </td>
              </tr>
            )}
            {jobs.map((job) => (
              <tr
                key={job.id}
                onClick={() => onSelect?.(job.id)}
                className={clsx('hover:bg-[#19212c]', onSelect && 'cursor-pointer')}
              >
                {!compact && (
                  <td className="h-[48px] whitespace-nowrap border-t border-[#222a35] px-[16px] font-mono text-[#71a6e8]">#{job.id}</td>
                )}
                <td className="h-[48px] whitespace-nowrap border-t border-[#222a35] px-[16px] text-[#8b96a7]">{formatDateTime(job.requestedAt)}</td>
                <td className="h-[48px] whitespace-nowrap border-t border-[#222a35] px-[16px]">
                  <span className="flex items-center gap-1.5 font-medium text-[#b4bdca]">
                    <i
                      className="size-1.5 rounded-full shadow-[0_0_6px_currentColor]"
                      style={{ background: JOB_KIND_META[job.kind].color, color: JOB_KIND_META[job.kind].color }}
                    />
                    {JOB_KIND_META[job.kind].short}
                  </span>
                </td>
                <td className="h-[48px] whitespace-nowrap border-t border-[#222a35] px-[16px] text-[#8b96a7]">
                  {job.sggCd ? (findDistrictLabel(job.sggCd)?.replace(/^\S+ /, '') ?? job.sggCd) : '-'}
                  {job.dealYmd ? ` · ${formatYm(job.dealYmd)}` : ''}
                </td>
                <td className="h-[48px] whitespace-nowrap border-t border-[#222a35] px-[16px]">
                  <span className={clsx('rounded border px-1.5 py-1 text-[10px]', job.method === '자동' ? 'border-[#2f4a69] text-[#7aaee9]' : 'border-[#3d4653] text-[#8f99a8]')}>
                    {job.method}
                  </span>
                </td>
                <td className="h-[48px] whitespace-nowrap border-t border-[#222a35] px-[16px] text-[#8b96a7]">{formatCount(job.requestedCount)}</td>
                <td
                  className="h-[48px] whitespace-nowrap border-t border-[#222a35] px-[16px] text-[#34d399]"
                  title={
                    job.kind === 'complex_info'
                      ? '단지목록에 없던 새 단지를 등록한 건수'
                      : job.kind === 'rematch'
                        ? '재매칭은 기존 거래의 단지 연결만 채우므로 항상 0건'
                        : job.kind === 'cleanup'
                          ? '삭제된 거래 수(매매+전월세 합) - 신규 저장이 아니라 삭제된 건수다'
                          : undefined
                  }
                >
                  {job.kind === 'cleanup'
                    ? job.addedCount != null
                      ? `-${job.addedCount.toLocaleString()}`
                      : '-'
                    : job.addedCount != null
                      ? `+${job.addedCount.toLocaleString()}`
                      : '-'}
                </td>
                <td
                  className="h-[48px] whitespace-nowrap border-t border-[#222a35] px-[16px] text-[#8b96a7]"
                  title={
                    job.kind === 'complex_info'
                      ? '단지목록에 이미 있던 단지에 주소·세대수 등 상세정보를 채우거나 갱신한 건수 (이 단지정보를 처음 조회한 경우도 포함됨)'
                      : job.kind === 'rematch'
                        ? '단지와 연결되지 않았던 기존 거래 중, 이번에 다시 매칭해 연결한 거래 건수'
                        : job.kind === 'cleanup'
                          ? '같이 삭제된 건물(apartments) 수'
                          : undefined
                  }
                >
                  {formatCount(job.updatedCount)}
                </td>
                {!compact && (
                  <td className={clsx('h-[48px] whitespace-nowrap border-t border-[#222a35] px-[16px]', job.failedCount ? 'text-accent-red' : 'text-[#8b96a7]')}>
                    {formatCount(job.failedCount)}
                  </td>
                )}
                <td className="h-[48px] whitespace-nowrap border-t border-[#222a35] px-[16px] text-[#8b96a7]">{formatDuration(job.durationMs)}</td>
                <td className="h-[48px] whitespace-nowrap border-t border-[#222a35] px-[16px]">
                  <StateBadge state={job.state} />
                </td>
                <td className="h-[48px] whitespace-nowrap border-t border-[#222a35] px-[16px] text-[#8b96a7]">
                  {onSelect && <AdminIcon name="chevron" size={15} />}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </AdminPanel>
  )
}
