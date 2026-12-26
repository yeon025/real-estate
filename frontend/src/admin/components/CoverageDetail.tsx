import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import clsx from 'clsx'
import { AdminPanel, AdminPanelHead } from './AdminPanel'
import { AdminIcon } from './AdminIcon'
import { CleanupConfirmModal } from './CleanupConfirmModal'
import {
  confirmCleanup,
  getCleanupPreview,
  getCoverageMonths,
  type CleanupConfirmResponse,
  type CleanupPreview,
  type CoverageDistrict,
  type CoverageMonth,
} from '../api/adminApi'
import { ApiError } from '../../api/client'
import { formatYm, nextYm } from '../coverage'
import { DATASET_GROUP_META } from '../meta'
import { findDistrictLabel } from '../regionCodes'

interface Props {
  code: string
  district: CoverageDistrict | undefined
  toYm: string
  onClose: () => void
  onCleaned?: () => void
}

// 전월세 실거래 공개는 2011년부터라서 그래프도 이 달부터 그린다.
const RENT_START_YM = '201101'

function monthRange(from: string, to: string): string[] {
  const out: string[] = []
  for (let ym = from; ym <= to && out.length < 240; ym = nextYm(ym)) out.push(ym)
  return out
}

export function CoverageDetail({ code, district, toYm, onClose, onCleaned }: Props) {
  const navigate = useNavigate()
  const [months, setMonths] = useState<{ sale: CoverageMonth[]; rent: CoverageMonth[] } | null>(null)
  const [error, setError] = useState(false)
  const [cleanupPreview, setCleanupPreview] = useState<CleanupPreview | null>(null)
  const [cleanupPreviewing, setCleanupPreviewing] = useState(false)
  const [cleanupConfirming, setCleanupConfirming] = useState(false)
  const [cleanupError, setCleanupError] = useState<string | null>(null)
  const [cleanupResult, setCleanupResult] = useState<CleanupConfirmResponse | null>(null)

  useEffect(() => {
    let cancelled = false
    setMonths(null)
    setError(false)
    setCleanupPreview(null)
    setCleanupError(null)
    setCleanupResult(null)
    getCoverageMonths(code)
      .then((res) => !cancelled && setMonths(res))
      .catch(() => !cancelled && setError(true))
    return () => {
      cancelled = true
    }
  }, [code])

  const label = findDistrictLabel(code) ?? code
  const hasComplexList = Boolean(district?.complex && district.complex.storedCount > 0)
  const unmatchedTotal = (district?.sale?.unmatchedCount ?? 0) + (district?.rent?.unmatchedCount ?? 0)
  const canCleanup = hasComplexList && unmatchedTotal > 0

  const openCleanupPreview = async () => {
    setCleanupError(null)
    setCleanupResult(null)
    setCleanupPreviewing(true)
    try {
      setCleanupPreview(await getCleanupPreview(code))
    } catch (err) {
      setCleanupError(err instanceof ApiError ? err.message : '미리보기를 불러오지 못했습니다.')
    } finally {
      setCleanupPreviewing(false)
    }
  }

  const runCleanup = async () => {
    setCleanupConfirming(true)
    try {
      const res = await confirmCleanup(code)
      setCleanupPreview(null)
      setCleanupResult(res)
      onCleaned?.()
    } catch (err) {
      setCleanupPreview(null)
      setCleanupError(err instanceof ApiError ? err.message : '삭제에 실패했습니다.')
    } finally {
      setCleanupConfirming(false)
    }
  }

  return (
    <AdminPanel>
      <AdminPanelHead
        eyebrow="DISTRICT DETAIL"
        title={label}
        right={
          <button type="button" onClick={onClose} className="rounded border border-border-4 px-2 py-1 text-[11px] text-[#8b96a7] hover:bg-[#19212c]">
            닫기
          </button>
        }
      />
      <div className="space-y-5 p-[18px]">
        {error && <p className="text-[12px] text-accent-red">월별 데이터를 불러오지 못했습니다.</p>}
        {!months && !error && <p className="text-[12px] text-text-tertiary">불러오는 중...</p>}
        {months && (
          <>
            <MonthBars title="매매" color={DATASET_GROUP_META.sale.color} data={months.sale} toYm={toYm} />
            <MonthBars title="전월세" color={DATASET_GROUP_META.rent.color} data={months.rent} toYm={toYm} startYm={RENT_START_YM} />
          </>
        )}

        <div className="grid grid-cols-2 gap-2.5 text-[11px] text-[#8b96a7]">
          <Stat label="등록 단지" value={district?.complex ? `${district.complex.storedCount.toLocaleString()}개` : '없음'} />
          <Stat label="기본정보 미수집" value={district?.complex ? `${(district.complex.missingInfoCount ?? 0).toLocaleString()}개` : '-'} />
          <Stat label="매매 미연결" value={district?.sale ? `${(district.sale.unmatchedCount ?? 0).toLocaleString()}건` : '-'} />
          <Stat label="전월세 미연결" value={district?.rent ? `${(district.rent.unmatchedCount ?? 0).toLocaleString()}건` : '-'} />
        </div>

        <div className="rounded border border-[#2b3542] bg-[#111720] p-3">
          <div className="flex items-center justify-between gap-2">
            <div>
              <span className="block text-[11px] font-semibold text-[#b4bdca]">매칭 안 된 데이터 정리</span>
              <span className="mt-0.5 block text-[10px] text-[#6c788b]">
                {hasComplexList
                  ? '단지에 연결 안 된 건물·거래를 지웁니다. 삭제하면 되돌릴 수 없습니다.'
                  : '먼저 단지 목록을 수집해야 정리할 수 있습니다.'}
              </span>
            </div>
            <button
              type="button"
              disabled={!canCleanup || cleanupPreviewing}
              onClick={() => void openCleanupPreview()}
              className="flex h-[32px] shrink-0 items-center gap-1.5 rounded-md border border-[#63313a] px-2.5 text-[11px] text-accent-red hover:bg-[#321b22] disabled:cursor-not-allowed disabled:opacity-40"
            >
              <AdminIcon name="trash" size={15} />
              {cleanupPreviewing ? '확인 중...' : '정리'}
            </button>
          </div>
          {cleanupError && <p className="mt-2 text-[10px] text-accent-red">{cleanupError}</p>}
          {cleanupResult && (
            <p className="mt-2 text-[10px] text-[#34d399]">
              건물 {cleanupResult.deletedApartmentCount.toLocaleString()}개, 거래 {cleanupResult.deletedTransactionCount.toLocaleString()}건을 지웠습니다.
            </p>
          )}
        </div>

        <button
          type="button"
          onClick={() => navigate('/admin/collect')}
          className="flex h-[37px] w-full items-center justify-center gap-1.5 rounded-md border border-[#344255] text-[11px] text-[#89b9f3] hover:border-[#5486bf] hover:bg-[#182538]"
        >
          <AdminIcon name="download" size={16} /> 데이터 수집으로 이동
        </button>
      </div>

      {cleanupPreview && (
        <CleanupConfirmModal
          close={() => setCleanupPreview(null)}
          confirm={() => void runCleanup()}
          preview={cleanupPreview}
          confirming={cleanupConfirming}
          districtLabel={label}
        />
      )}
    </AdminPanel>
  )
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded border border-border-3 bg-surface-3 p-3">
      <span className="block text-[10px] text-[#616d80]">{label}</span>
      <strong className="mt-1 block text-[13px] font-medium text-[#aeb7c4]">{value}</strong>
    </div>
  )
}

function MonthBars({ title, color, data, toYm, startYm }: { title: string; color: string; data: CoverageMonth[]; toYm: string; startYm?: string }) {
  const byYm = new Map(data.map((m) => [m.ym, m]))
  const max = Math.max(1, ...data.map((m) => m.count))
  const first = data.length ? data[0].ym : null
  const last = data.length ? data[data.length - 1].ym : null
  // startYm이 있으면 그 달부터, 없으면 첫 데이터 달부터 그린다. 둘 다 없으면 그릴 것이 없다.
  const from = startYm && (!first || startYm < first) ? startYm : (first ?? startYm)
  const axis = from ? monthRange(from, toYm) : []
  // 시작월(또는 첫 데이터)부터 마지막 데이터 달 사이에 비어 있는 달을 '빈 달'로 강조한다.
  const isGap = (ym: string) => !byYm.has(ym) && last != null && ym < last
  const gapCount = axis.filter(isGap).length

  // 오래된 달이 왼쪽에 있으므로 처음에 오른쪽 끝(최근)이 보이도록 스크롤한다.
  const scrollRef = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const el = scrollRef.current
    if (el) el.scrollLeft = el.scrollWidth
  }, [axis.length])

  return (
    <div>
      <div className="mb-1.5 flex items-baseline justify-between">
        <span className="text-[12px] font-semibold text-text-primary">{title}</span>
        <span className="text-[10px] text-[#6c788b]">
          {data.length === 0 ? '저장된 데이터 없음' : `${formatYm(first)} ~ ${formatYm(last)} · 빈 달 ${gapCount}개`}
        </span>
      </div>
      <div ref={scrollRef} className="scroll-hover overflow-x-auto pb-1">
        <div className="flex h-[64px] items-end gap-[2px]" style={{ minWidth: axis.length * 12 }}>
          {axis.map((ym) => {
            const m = byYm.get(ym)
            return (
              <div
                key={ym}
                title={`${formatYm(ym)} · ${m ? `${m.count.toLocaleString()}건` : '데이터 없음'}`}
                className={clsx('w-2.5 shrink-0 rounded-sm', !m && isGap(ym) && 'h-full border border-dashed border-[#63313a] bg-[#321b22]/40', !m && !isGap(ym) && 'h-px bg-[#2a3340]')}
                style={m ? { height: `${Math.max(6, (m.count / max) * 100)}%`, background: color } : undefined}
              />
            )
          })}
        </div>
        <div className="flex gap-[2px]" style={{ minWidth: axis.length * 12 }}>
          {axis.map((ym) => (
            <div key={ym} className="w-2.5 shrink-0 text-[8px] leading-3 text-[#5f6a7c]">
              {ym.endsWith('01') ? ym.slice(2, 4) : ''}
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
