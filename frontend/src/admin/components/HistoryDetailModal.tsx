import { useEffect, useState } from 'react'
import { AdminIcon } from './AdminIcon'
import { AdminModalBackdrop } from './AdminModal'
import { StateBadge } from './StateBadge'
import { collectCall, getJobDetail } from '../api/adminApi'
import { formatCount, formatDateTime, formatDuration } from '../format'
import { JOB_KIND_META } from '../meta'
import type { JobDetail } from '../types'

// 원본 응답은 JSON(단지목록/상세) 또는 XML(매매/전세)로 온다. JSON이면 들여쓰기를 살려 보여주고,
// 파싱이 안 되면(XML이거나 여러 페이지를 합친 배열 등) 원문을 그대로 보여준다.
function formatRawResponse(raw: string | null | undefined): string {
  if (!raw) return '(응답 본문 없음)'
  try {
    return JSON.stringify(JSON.parse(raw), null, 2)
  } catch {
    return raw
  }
}

export function HistoryDetailModal({
  id,
  close,
  onRetried,
}: {
  id: number
  close: () => void
  onRetried: () => void
}) {
  const [job, setJob] = useState<JobDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [retrying, setRetrying] = useState(false)
  const [retryResult, setRetryResult] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    getJobDetail(id)
      .then((detail) => {
        if (!cancelled) setJob(detail)
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [id])

  const retry = async () => {
    if (!job) return
    setRetrying(true)
    setRetryResult(null)
    try {
      const res = await collectCall(job.kind, job.requestParams)
      setRetryResult(res.state === 'previewed' ? `재시도 성공 · 새 작업 #${res.jobId} 생성됨 (미반영 상태)` : `재시도 실패 · ${res.errorTitle ?? ''}`)
      onRetried()
    } catch {
      setRetryResult('재시도 요청에 실패했습니다.')
    } finally {
      setRetrying(false)
    }
  }

  return (
    <AdminModalBackdrop close={close}>
      <div
        className="scroll-hover max-h-[88vh] w-[min(720px,calc(100vw-30px))] overflow-auto rounded-[9px] border border-[#3a4554] bg-surface-2 shadow-[0_24px_80px_rgba(0,0,0,0.8)]"
        onMouseDown={(e) => e.stopPropagation()}
      >
        <div className="flex justify-between border-b border-border-1 p-[21px]">
          <div>
            <span className="text-[10px] font-bold tracking-wide text-[#5e8fc8]">COLLECTION JOB DETAIL</span>
            <h3 className="mt-1 font-mono text-[17px] text-text-primary">#{id}</h3>
            {job && (
              <p className="mt-1 text-[11px] text-[#657184]">
                {formatDateTime(job.requestedAt)} · {JOB_KIND_META[job.kind].label}
              </p>
            )}
          </div>
          <button type="button" onClick={close} className="text-[#687487]" aria-label="닫기">
            <AdminIcon name="close" />
          </button>
        </div>

        {loading && <div className="p-[30px] text-center text-[12px] text-[#657184]">불러오는 중...</div>}

        {!loading && job && (
          <>
            <div className="flex items-center gap-3 border-b border-border-1 bg-[#111720] px-[21px] py-2.5 text-[10px] text-[#6c788b]">
              <StateBadge state={job.state} />
              <span>소요 시간 {formatDuration(job.durationMs)}</span>
              <span>수집 방식 {job.method}</span>
              <span>HTTP {job.httpStatus ?? '-'}</span>
            </div>
            <div className="m-[18px] grid grid-cols-2 gap-px overflow-hidden rounded-md border border-border-1 bg-border-1">
              <div className="bg-surface-2 p-[14px]">
                <span className="block text-[10px] text-[#626e81]">요청 파라미터</span>
                <strong className="mt-1 block break-all text-[11px] font-medium text-[#abb5c3]">
                  {JSON.stringify(job.requestParams)}
                </strong>
              </div>
              <div className="bg-surface-2 p-[14px]">
                <span className="block text-[10px] text-[#626e81]">요청 / 응답 시각</span>
                <strong className="mt-1 block text-[11px] font-medium text-[#abb5c3]">
                  {formatDateTime(job.requestedAt)} → {formatDateTime(job.respondedAt)}
                </strong>
              </div>
              <div className="bg-surface-2 p-[14px]">
                <span className="block text-[10px] text-[#626e81]">수집 데이터</span>
                <strong className="mt-1 block text-[11px] font-medium text-[#abb5c3]">{formatCount(job.requestedCount)}건</strong>
              </div>
              <div className="bg-surface-2 p-[14px]">
                <span className="block text-[10px] text-[#626e81]">DB 반영 결과</span>
                <strong className="mt-1 block text-[11px] font-medium text-[#abb5c3]">
                  {job.kind === "complex_info"
                    ? `단지 등록 ${formatCount(job.addedCount)} · 정보 반영 ${formatCount(job.updatedCount)} · 실패 ${formatCount(job.failedCount)}`
                    : job.kind === "rematch"
                      ? `재매칭 ${formatCount(job.updatedCount)}건`
                      : job.kind === "cleanup"
                        ? `삭제된 거래 ${formatCount(job.addedCount)} · 삭제된 건물 ${formatCount(job.updatedCount)}`
                        : `신규 저장 ${formatCount(job.addedCount)} · 중복 확인 ${formatCount(job.updatedCount)} · 실패 ${formatCount(job.failedCount)}`}
                </strong>
              </div>
            </div>
            {job.errorTitle && (
              <div className="mx-[18px] mb-[18px] flex gap-2.5 rounded-md border border-[#66303a] bg-[#321b22] p-[14px] text-accent-red">
                <AdminIcon name="alert" />
                <p>
                  <strong className="block text-[11px]">{job.errorTitle}</strong>
                  {job.errorDetail && <span className="mt-1 block whitespace-pre-line text-[10px] leading-[1.6] text-[#aa6670]">{job.errorDetail}</span>}
                </p>
              </div>
            )}
            <div className="mx-[18px] mb-1.5 flex justify-between text-[10px] text-[#778396]">
              <span>원본 응답 미리보기</span>
              <b className="font-normal text-[#586476]">raw</b>
            </div>
            <pre className="scroll-hover mx-[18px] max-h-[254px] overflow-auto whitespace-pre rounded-md border border-[#28313d] bg-[#0b1017] p-[16px] font-mono text-[10px] leading-[1.65] text-[#8eb9e8]">
              <code>
                {job.state === 'success' && !job.rawResponse
                  ? '(성공한 수집은 저장 용량을 아끼기 위해 원본 응답을 보관하지 않습니다)'
                  : formatRawResponse(job.rawResponse)}
              </code>
            </pre>
            {retryResult && <p className="mx-[18px] mt-2.5 text-[11px] text-[#8b96a7]">{retryResult}</p>}
            <div className="m-[18px] flex justify-end gap-1.5">
              <button type="button" onClick={close} className="h-[38px] min-w-[94px] rounded-md border border-[#35404f] px-3.5 text-[11px] text-[#8b96a7]">
                닫기
              </button>
              {(job.state === 'failed' || job.state === 'warning') && (
                <button
                  type="button"
                  onClick={retry}
                  disabled={retrying}
                  className="flex h-[38px] min-w-[94px] items-center justify-center gap-1.5 rounded-md bg-[#2867ad] px-3.5 text-[11px] text-white disabled:opacity-55"
                >
                  {retrying ? <span className="size-3 animate-spin rounded-full border-[1.5px] border-white/30 border-t-white" /> : <AdminIcon name="refresh" size={17} />}
                  {retrying ? '재시도 중...' : '같은 조건으로 재시도'}
                </button>
              )}
            </div>
          </>
        )}
      </div>
    </AdminModalBackdrop>
  )
}
