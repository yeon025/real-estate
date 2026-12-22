import { useEffect, useMemo, useRef, useState } from 'react'
import clsx from 'clsx'
import { AppShell } from '../components/layout/AppShell'
import { FilterBar } from '../components/ui/FilterBar'
import { Dropdown } from '../components/ui/Dropdown'
import { SimpleMetric } from '../components/ui/MetricCard'
import { OfficialValueBarChart } from '../components/charts/OfficialValueBarChart'
import { Card, CardHeader } from '../components/ui/Card'
import { useApartment } from '../context/ApartmentContext'
import { useAuth } from '../auth'
import { ApiError } from '../api/client'
import {
  getOfficialPriceHistory,
  getOfficialPriceUnits,
  getPreferredUnit,
  getTransactions,
  savePreferredUnit,
} from '../api/endpoints'
import { formatWon } from '../utils/format'
import type { ApiOfficialPriceHistoryPoint, ApiOfficialPriceUnit, ApiPreferredUnit } from '../types'
import infoIcon from '../assets/icons/info.svg'

const HISTORY_PAGE_SIZE_FALLBACK = 5
const HISTORY_CARD_HEADER_HEIGHT = 54
const HISTORY_FOOTER_MIN_HEIGHT = 40

export function OfficialValuePage() {
  const { selected } = useApartment()
  const { isGuest } = useAuth()
  const [units, setUnits] = useState<ApiOfficialPriceUnit[]>([])
  const [history, setHistory] = useState<ApiOfficialPriceHistoryPoint[]>([])
  const [latestSaleAmount, setLatestSaleAmount] = useState<number | null>(null)
  const [dong, setDong] = useState('')
  const [ho, setHo] = useState('')
  const [loadingUnits, setLoadingUnits] = useState(true)
  const [unavailable, setUnavailable] = useState(false)
  const [savedUnit, setSavedUnit] = useState<{ dong: string; ho: string } | null>(null)
  const [saving, setSaving] = useState(false)
  const [historyPage, setHistoryPage] = useState(1)
  const [historyPageSize, setHistoryPageSize] = useState(HISTORY_PAGE_SIZE_FALLBACK)
  const [historyRowHeight, setHistoryRowHeight] = useState<number | null>(null)
  const leftColRef = useRef<HTMLDivElement | null>(null)
  const historyRowRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    if (!selected) return
    let cancelled = false
    setLoadingUnits(true)
    setUnavailable(false)
    setSavedUnit(null)

    // 게스트는 선호 동/호를 저장할 계정이 없으므로(서버 호출이 401이 됨) 빈 값으로 대체한다.
    const preferredUnit = isGuest
      ? Promise.resolve<ApiPreferredUnit>({ dongNm: null, hoNm: null })
      : getPreferredUnit(selected.id)

    Promise.all([getOfficialPriceUnits(selected.id), getTransactions(selected.id, '매매', 1, 1), preferredUnit])
      .then(([prices, sale, preferred]) => {
        if (cancelled) return
        setUnits(prices.units)
        setLatestSaleAmount(sale.items[0]?.amount ?? null)
        const matched =
          preferred.dongNm != null &&
          preferred.hoNm != null &&
          prices.units.some((u) => u.dongNm === preferred.dongNm && u.hoNm === preferred.hoNm)
        setDong(matched ? preferred.dongNm! : prices.units[0]?.dongNm ?? '')
        setHo(matched ? preferred.hoNm! : prices.units[0]?.hoNm ?? '')
        setSavedUnit(matched ? { dong: preferred.dongNm!, ho: preferred.hoNm! } : null)
      })
      .catch((err) => {
        if (cancelled) return
        if (err instanceof ApiError && err.code === 'PNU_UNAVAILABLE') setUnavailable(true)
        setUnits([])
      })
      .finally(() => {
        if (!cancelled) setLoadingUnits(false)
      })

    return () => {
      cancelled = true
    }
  }, [selected?.id, isGuest])

  useEffect(() => {
    if (!selected || !dong || !ho) {
      setHistory([])
      return
    }
    let cancelled = false

    getOfficialPriceHistory(selected.id, dong, ho).then((res) => {
      if (!cancelled) {
        setHistory(res.history)
        setHistoryPage(1)
      }
    })

    return () => {
      cancelled = true
    }
  }, [selected?.id, dong, ho])

  // 공시가격 내역 카드가 옆 차트와 같은 높이로 늘어나므로, 그 안에 들어갈 행 수를
  // 실제 렌더된 행 높이로 측정해 정해서 바닥에 빈 공백이 남지 않게 한다.
  useEffect(() => {
    const leftEl = leftColRef.current
    if (!leftEl) return

    const recompute = () => {
      const rowHeight = historyRowRef.current?.getBoundingClientRect().height
      if (!rowHeight) return
      setHistoryRowHeight(rowHeight)
      const available = leftEl.getBoundingClientRect().height - HISTORY_CARD_HEADER_HEIGHT - HISTORY_FOOTER_MIN_HEIGHT
      setHistoryPageSize(Math.max(1, Math.floor(available / rowHeight)))
    }

    recompute()
    const ro = new ResizeObserver(recompute)
    ro.observe(leftEl)
    return () => ro.disconnect()
  }, [history.length])

  const dongOptions = useMemo(
    () => Array.from(new Set(units.map((u) => u.dongNm))).sort((a, b) => a.localeCompare(b, undefined, { numeric: true })),
    [units],
  )
  const hoOptions = useMemo(
    () =>
      units
        .filter((u) => u.dongNm === dong)
        .map((u) => u.hoNm)
        .sort((a, b) => a.localeCompare(b, undefined, { numeric: true })),
    [units, dong],
  )
  const selectedUnit = units.find((u) => u.dongNm === dong && u.hoNm === ho)
  const isSavedUnit = savedUnit?.dong === dong && savedUnit?.ho === ho

  async function handleSavePreferred() {
    if (!selected || !dong || !ho || saving || isGuest) return
    setSaving(true)
    try {
      await savePreferredUnit(selected.id, dong, ho)
      setSavedUnit({ dong, ho })
    } finally {
      setSaving(false)
    }
  }

  const unitHistory = useMemo(() => [...history].sort((a, b) => a.year.localeCompare(b.year)), [history])
  const historyDesc = useMemo(() => [...unitHistory].reverse(), [unitHistory])
  const historyTotalPages = Math.max(1, Math.ceil(historyDesc.length / historyPageSize))
  const currentHistoryPage = Math.min(historyPage, historyTotalPages)
  const pagedHistory = historyDesc.slice(
    (currentHistoryPage - 1) * historyPageSize,
    currentHistoryPage * historyPageSize,
  )

  if (!selected) return <AppShell>{null}</AppShell>

  const loading = loadingUnits
  const latest = unitHistory[unitHistory.length - 1]
  const previous = unitHistory[unitHistory.length - 2]
  const ratio = latest && latestSaleAmount ? ((latest.value / latestSaleAmount) * 100).toFixed(1) : null

  const metrics = [
    { label: latest ? `${latest.year}년 공시가격` : '공시가격', value: latest ? formatWon(latest.value) : '데이터 없음' },
    { label: previous ? `${previous.year}년 공시가격` : '전년 공시가격', value: previous ? formatWon(previous.value) : '-' },
    {
      label: '전년 대비 변동액',
      value: latest && previous ? formatWon(latest.value - previous.value) : '-',
    },
    { label: '실거래가 대비 비율', value: ratio ? `${ratio}%` : '-' },
  ]

  return (
    <AppShell>
      <div className="pb-2 pt-1">
        <p className="text-[9px] font-bold tracking-[1.5px] text-[#5987bd]">OFFICIAL ASSESSMENT</p>
        <h1 className="pt-1.5 text-[24px] font-semibold text-text-primary">공시가격 분석</h1>
        <p className="pt-1 text-[12px] text-text-tertiary">동·호별 공동주택 공시가격과 연도별 변화를 확인합니다.</p>
      </div>

      <div className="flex items-center gap-3 rounded-lg border border-[#42375e] bg-[#1b1929] px-3.5 py-3">
        <img src={infoIcon} alt="" className="size-[18px] shrink-0" />
        <div>
          <p className="text-[12px] font-bold text-accent-purple">공시가격은 연 1회 산정되는 행정 기준가격입니다.</p>
          <p className="pt-0.5 text-[11px] text-[#817993]">
            실거래 시장가격과 산정 목적 및 기준일이 다르므로 직접적인 시세로 해석하지 마세요.
          </p>
        </div>
      </div>

      {!loading && units.length === 0 ? (
        <div className="flex flex-col items-center gap-2 pt-10 text-[12px] text-text-tertiary">
          <p>
            {unavailable
              ? '이 단지는 주소 정보가 없어 공시가격을 조회할 수 없습니다. 관리자에게 단지 기본정보 수집을 요청하세요.'
              : '이 단지는 조회 가능한 공시가격 데이터가 없습니다.'}
          </p>
        </div>
      ) : (
        <>
          <div className="pt-3">
            <FilterBar>
              <Dropdown
                label="동 선택"
                value={dong ? `${dong}동` : ''}
                options={dongOptions.map((d) => `${d}동`)}
                onChange={(v) => setDong(v.replace(/동$/, ''))}
              />
              <Dropdown
                label="호 선택"
                value={ho ? `${ho}호` : ''}
                options={hoOptions.map((h) => `${h}호`)}
                onChange={(v) => setHo(v.replace(/호$/, ''))}
              />
              {selectedUnit?.excluUseAr != null && (
                <span className="flex items-center px-2 text-[12px] text-text-tertiary">전용 {selectedUnit.excluUseAr}㎡</span>
              )}
              <button
                type="button"
                onClick={handleSavePreferred}
                disabled={saving || !dong || !ho || isSavedUnit || isGuest}
                title={isGuest ? '게스트는 선호 동/호를 저장할 수 없어요. 로그인하면 저장돼요.' : undefined}
                className={clsx(
                  'h-[38px] shrink-0 rounded px-3 text-[12px] font-medium transition-colors disabled:cursor-default',
                  isSavedUnit
                    ? 'border border-border-4 bg-surface-3 text-text-tertiary'
                    : 'border border-accent-purple bg-accent-purple/10 text-accent-purple hover:bg-accent-purple/20',
                )}
              >
                {isSavedUnit ? '저장됨' : saving ? '저장 중...' : '저장'}
              </button>
            </FilterBar>
          </div>

          <div className="grid grid-cols-1 gap-2.5 pt-3 pb-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
            <div ref={leftColRef} className="flex min-w-0 flex-col gap-2.5">
              <div className="grid grid-cols-2 gap-2.5 lg:grid-cols-4">
                {metrics.map((m) => (
                  <SimpleMetric key={m.label} {...m} />
                ))}
              </div>
              <OfficialValueBarChart
                data={unitHistory.slice(-6).map((h) => ({ year: h.year, value: h.value, display: formatWon(h.value) }))}
              />
            </div>
            <Card className="flex h-full flex-col">
              <CardHeader eyebrow="HISTORY" title="공시가격 내역" />
              <div
                className="px-1"
                style={historyRowHeight ? { minHeight: historyRowHeight * historyPageSize } : undefined}
              >
                {pagedHistory.map((row, i) => (
                  <div
                    key={row.year}
                    ref={i === 0 ? historyRowRef : undefined}
                    className="grid grid-cols-[1fr_1.4fr_0.6fr] gap-2 border-b border-[#252d38] p-3.5 last:border-0"
                  >
                    <span className="text-[12px] text-[#768295]">{row.year}년</span>
                    <span className="text-[12px] font-medium text-[#d3d8e1]">{formatWon(row.value)}</span>
                    <span
                      className={clsx(
                        'text-right text-[12px] font-bold',
                        row.changePct == null ? 'text-[#768295]' : row.changePct > 0 ? 'text-accent-red' : 'text-[#3985f7]',
                      )}
                    >
                      {row.changePct == null ? '-' : `${row.changePct > 0 ? '+' : ''}${row.changePct}%`}
                    </span>
                  </div>
                ))}
              </div>
              {historyDesc.length > 0 && (
                <div className="flex flex-1 items-center justify-center gap-3 border-t border-[#252d38] text-[11px] text-text-tertiary">
                  <button
                    type="button"
                    disabled={currentHistoryPage <= 1}
                    onClick={() => setHistoryPage((p) => p - 1)}
                    className="disabled:opacity-40"
                  >
                    이전
                  </button>
                  <span>
                    {currentHistoryPage} / {historyTotalPages}
                  </span>
                  <button
                    type="button"
                    disabled={currentHistoryPage >= historyTotalPages}
                    onClick={() => setHistoryPage((p) => p + 1)}
                    className="disabled:opacity-40"
                  >
                    다음
                  </button>
                </div>
              )}
            </Card>
          </div>
        </>
      )}
    </AppShell>
  )
}
