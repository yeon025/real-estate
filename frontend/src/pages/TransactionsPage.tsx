import { useEffect, useMemo, useState } from 'react'
import clsx from 'clsx'
import { AppShell } from '../components/layout/AppShell'
import { PillTabs, UnderlineTabs } from '../components/ui/PillTabs'
import { Dropdown } from '../components/ui/Dropdown'
import { SimpleMetric } from '../components/ui/MetricCard'
import { SaleTrendChart } from '../components/charts/SaleTrendChart'
import type { ActualPoint } from '../components/charts/SaleTrendChart'
import { TransactionTable } from '../components/ui/TransactionTable'
import { SERIES } from '../data/mock'
import { useApartment } from '../context/ApartmentContext'
import { getAreas, getMonthly, getStats, getTransactions } from '../api/endpoints'
import { formatArea, formatDate, formatFloor, formatWon } from '../utils/format'
import { RANGE_OPTIONS, RANGE_TO_PERIOD, WEEKLY_TREND_RANGES } from '../utils/period'
import type { ApiStats, ApiTransaction, DealType, Transaction } from '../types'

type MetricLabels = { avg: string; median: string; count: string }
type TrendPoint = { month: string; date: string; value: number; max: number; min: number }

// 실거래가 산점도는 선택한 기간(최대 '전체')의 거래를 전부 가져와야 평균선과 같은 기간을 덮는다.
// size=1000으로 자르면 기본 정렬("계약일 최신순")상 최신 거래만 남아 오래된 거래가 통째로
// 빠지고, 그래서 점이 최근 연도에만 몰려 찍히는 문제가 생긴다 - 가장 거래가 많은 단지도
// 1만 건을 넘지 않아 이 값이면 '전체' 기간이어도 항상 전부 가져온다.
const CHART_POINT_FETCH_SIZE = 20000

const METRIC_LABELS: Record<DealType, MetricLabels> = {
  매매: { avg: '평균 거래가', median: '중위 가격', count: '거래량' },
  전세: { avg: '평균 보증금', median: '중위 가격', count: '거래량' },
  월세: { avg: '평균 월세', median: '중위 가격', count: '거래량' },
}

function toDisplayTransaction(tx: ApiTransaction): Transaction {
  return {
    date: formatDate(tx.date),
    type: tx.type,
    area: formatArea(tx.area),
    floor: formatFloor(tx.floor),
    deposit: tx.deposit != null ? formatWon(tx.deposit) : '-',
    rent: tx.rent != null ? `${tx.rent}만` : '-',
    amount: tx.amount != null ? formatWon(tx.amount) : '-',
    dealingType: tx.dealingType,
    cancelled: tx.cancelled,
    cancelledDate: tx.cancelledDate,
    contractType: tx.contractType,
    contractTerm: tx.contractTerm,
  }
}

function buildMetrics(
  labels: MetricLabels,
  valueFmt: (v: number | null) => string,
  stats: ApiStats | null,
): { label: string; value: string; meta?: string }[] {
  return [
    { label: labels.avg, value: stats ? valueFmt(stats.avg) : '-' },
    { label: labels.median, value: stats ? valueFmt(stats.median) : '-' },
    { label: '최고가', value: stats ? valueFmt(stats.max) : '-' },
    { label: '최저가', value: stats ? valueFmt(stats.min) : '-' },
    { label: labels.count, value: stats ? `${stats.count}건` : '-' },
  ]
}

function buildRentMetrics(depositStats: ApiStats | null, rentStats: ApiStats | null) {
  const combine = (d: number | null | undefined, r: number | null | undefined) =>
    d != null && r != null ? `${formatWon(d)} / ${r}만` : '-'
  return [
    { label: '평균 보증금/월세', value: combine(depositStats?.avg, rentStats?.avg) },
    { label: '중위 보증금/월세', value: combine(depositStats?.median, rentStats?.median) },
    { label: '최고가', value: combine(depositStats?.max, rentStats?.max) },
    { label: '최저가', value: combine(depositStats?.min, rentStats?.min) },
    { label: '거래량', value: rentStats ? `${rentStats.count}건` : '-' },
  ]
}

export function TransactionsPage() {
  const { selected } = useApartment()
  const [dealType, setDealType] = useState<DealType>('매매')
  const [area, setArea] = useState('전체')
  const [areaOptions, setAreaOptions] = useState<string[]>(['전체'])
  const [range, setRange] = useState('1Y')
  const [sort, setSort] = useState('계약일 최신순')

  const [stats, setStats] = useState<ApiStats | null>(null)
  const [saleStatsForRatio, setSaleStatsForRatio] = useState<ApiStats | null>(null)
  const [trendData, setTrendData] = useState<TrendPoint[]>([])
  const [depositStats, setDepositStats] = useState<ApiStats | null>(null)
  const [depositTrendData, setDepositTrendData] = useState<TrendPoint[]>([])
  const [actualData, setActualData] = useState<ActualPoint[]>([])
  const [depositActualData, setDepositActualData] = useState<ActualPoint[]>([])
  const [rentActualData, setRentActualData] = useState<ActualPoint[]>([])
  const [rows, setRows] = useState<Transaction[]>([])
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(10)
  const [total, setTotal] = useState(0)

  const isWeeklyPeriod = WEEKLY_TREND_RANGES.has(range)
  const period = RANGE_TO_PERIOD[range] ?? '전체'
  const areaValue = area !== '전체' ? Number.parseFloat(area) : null
  const filters = useMemo(
    () => ({ area: Number.isFinite(areaValue) ? areaValue : null, period, sort }),
    [areaValue, period, sort],
  )

  useEffect(() => {
    if (!selected) return
    let cancelled = false

    getAreas(selected.id).then((res) => {
      if (cancelled) return
      const options = ['전체', ...res.areas.map((a) => `${a.toFixed(2)}㎡`)]
      setAreaOptions(options)
      setArea((prev) => (options.includes(prev) ? prev : '전체'))
    })

    return () => {
      cancelled = true
    }
  }, [selected?.id])

  useEffect(() => {
    if (!selected) return
    let cancelled = false

    Promise.all([getStats(selected.id, dealType, filters), getMonthly(selected.id, dealType, filters)]).then(
      ([statsRes, monthlyRes]) => {
        if (cancelled) return
        setStats(statsRes)
        setTrendData(
          monthlyRes.points.map((p) => ({ month: p.month, date: p.date, value: p.avgAmount, max: p.max, min: p.min })),
        )
      },
    )

    return () => {
      cancelled = true
    }
  }, [selected?.id, dealType, filters])

  // 전세가율(전세 탭 전용 지표)은 매매와 전세를 동시에 봐야 하는 값이라, 전세 탭일 때만
  // 같은 필터로 매매 평균가를 따로 받아둔다.
  useEffect(() => {
    if (!selected || dealType !== '전세') {
      setSaleStatsForRatio(null)
      return
    }
    let cancelled = false

    getStats(selected.id, '매매', filters).then((statsRes) => {
      if (cancelled) return
      setSaleStatsForRatio(statsRes)
    })

    return () => {
      cancelled = true
    }
  }, [selected?.id, dealType, filters])

  useEffect(() => {
    if (!selected || dealType !== '월세') {
      setDepositStats(null)
      setDepositTrendData([])
      return
    }
    let cancelled = false

    Promise.all([
      getStats(selected.id, dealType, filters, 'deposit'),
      getMonthly(selected.id, dealType, filters, 'deposit'),
    ]).then(([statsRes, monthlyRes]) => {
      if (cancelled) return
      setDepositStats(statsRes)
      setDepositTrendData(
        monthlyRes.points.map((p) => ({ month: p.month, date: p.date, value: p.avgAmount, max: p.max, min: p.min })),
      )
    })

    return () => {
      cancelled = true
    }
  }, [selected?.id, dealType, filters])

  useEffect(() => {
    if (!selected || dealType === '월세') {
      setActualData([])
      return
    }
    let cancelled = false

    getTransactions(selected.id, dealType, 1, CHART_POINT_FETCH_SIZE, filters).then((txRes) => {
      if (cancelled) return
      const points = txRes.items
        .map((tx) => {
          const value = dealType === '매매' ? tx.amount : tx.deposit
          return value != null ? { x: new Date(tx.date).getTime(), y: value, date: formatDate(tx.date) } : null
        })
        .filter((p): p is ActualPoint => p != null)
        .sort((a, b) => a.x - b.x)
      setActualData(points)
    })

    return () => {
      cancelled = true
    }
  }, [selected?.id, dealType, filters])

  useEffect(() => {
    if (!selected || dealType !== '월세') {
      setDepositActualData([])
      setRentActualData([])
      return
    }
    let cancelled = false

    getTransactions(selected.id, '월세', 1, CHART_POINT_FETCH_SIZE, filters).then((txRes) => {
      if (cancelled) return
      const toPoints = (field: 'deposit' | 'rent') =>
        txRes.items
          .map((tx) => {
            const value = tx[field]
            return value != null ? { x: new Date(tx.date).getTime(), y: value, date: formatDate(tx.date) } : null
          })
          .filter((p): p is ActualPoint => p != null)
          .sort((a, b) => a.x - b.x)
      setDepositActualData(toPoints('deposit'))
      setRentActualData(toPoints('rent'))
    })

    return () => {
      cancelled = true
    }
  }, [selected?.id, dealType, filters])

  useEffect(() => {
    setPage(1)
  }, [selected?.id, dealType, filters, pageSize])

  useEffect(() => {
    if (!selected) return
    let cancelled = false

    getTransactions(selected.id, dealType, page, pageSize, filters).then((txRes) => {
      if (cancelled) return
      setRows(txRes.items.map(toDisplayTransaction))
      setTotal(txRes.total)
    })

    return () => {
      cancelled = true
    }
  }, [selected?.id, dealType, filters, page, pageSize])

  if (!selected) return <AppShell>{null}</AppShell>

  const jeonseRatio =
    dealType === '전세' && stats?.avg && saleStatsForRatio?.avg
      ? `${((stats.avg / saleStatsForRatio.avg) * 100).toFixed(1)}%`
      : null
  const metrics = buildMetrics(METRIC_LABELS[dealType], formatWon, stats)
  if (dealType === '전세') metrics[0] = { ...metrics[0], meta: `전세가율 ${jeonseRatio ?? '-'}` }

  return (
    <AppShell>
      <div className="flex flex-col items-start gap-3 pb-2 pt-1 sm:flex-row sm:items-end sm:justify-between sm:gap-16">
        <div className="sm:shrink-0">
          <p className="text-[9px] font-bold tracking-[1.5px] text-[#5987bd]">TRANSACTION ANALYTICS</p>
          <h1 className="pt-1.5 text-[24px] font-semibold text-text-primary">실거래가 분석</h1>
          <p className="pt-1 text-[12px] text-text-tertiary">계약별 실거래와 월별 가격 통계를 비교합니다.</p>
        </div>
        <div className="flex max-w-full flex-col items-start gap-1.5 sm:min-w-0 sm:flex-1 sm:items-end">
          <span className="text-[11px] text-text-tertiary">전용면적</span>
          <div className="scroll-hover flex max-w-full gap-0.5 overflow-x-auto rounded-lg border border-border-1 bg-surface-3 p-1">
            {areaOptions.map((a) => (
              <button
                key={a}
                type="button"
                onClick={() => setArea(a)}
                className={clsx(
                  'min-w-[52px] shrink-0 rounded px-2.5 py-1.5 text-[12px]',
                  area === a ? 'bg-[#26364b] text-[#8cc0ff]' : 'text-text-tertiary',
                )}
              >
                {a}
              </button>
            ))}
          </div>
        </div>
      </div>

      <UnderlineTabs options={['매매', '전세', '월세']} value={dealType} onChange={(v) => setDealType(v as DealType)} />

      {dealType === '월세' ? (
        <>
          <div className="grid grid-cols-2 gap-2.5 pt-3 md:grid-cols-3 lg:grid-cols-5">
            {buildRentMetrics(depositStats, stats).map((m) => (
              <SimpleMetric key={m.label} {...m} />
            ))}
          </div>
          <div className="pt-2.5">
            <SaleTrendChart
              title="월세 보증금 계약별 가격 분포"
              eyebrow={isWeeklyPeriod ? 'WEEKLY TREND' : 'MONTHLY TREND'}
              avgData={depositTrendData.map((p) => ({ x: new Date(p.date).getTime(), y: p.value, label: p.month }))}
              actualData={depositActualData}
              color={SERIES['전세'].color}
              fine={isWeeklyPeriod}
              right={<PillTabs options={RANGE_OPTIONS} value={range} onChange={setRange} />}
            />
          </div>

          <div className="pt-2.5">
            <SaleTrendChart
              title="월세 계약별 가격 분포"
              eyebrow={isWeeklyPeriod ? 'WEEKLY TREND' : 'MONTHLY TREND'}
              avgData={trendData.map((p) => ({ x: new Date(p.date).getTime(), y: p.value, label: p.month }))}
              actualData={rentActualData}
              color={SERIES['월세'].color}
              fine={isWeeklyPeriod}
              valueFormatter={(v) => `${Math.round(v)}만`}
              right={<PillTabs options={RANGE_OPTIONS} value={range} onChange={setRange} />}
            />
          </div>
        </>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-2.5 pt-3 md:grid-cols-3 lg:grid-cols-5">
            {metrics.map((m) => (
              <SimpleMetric key={m.label} {...m} />
            ))}
          </div>
          <div className="pt-2.5">
            <SaleTrendChart
              title={`${SERIES[dealType].label} 계약별 가격 분포`}
              eyebrow={isWeeklyPeriod ? 'WEEKLY TREND' : 'MONTHLY TREND'}
              avgData={trendData.map((p) => ({ x: new Date(p.date).getTime(), y: p.value, label: p.month }))}
              actualData={actualData}
              color={SERIES[dealType].color}
              fine={isWeeklyPeriod}
              right={<PillTabs options={RANGE_OPTIONS} value={range} onChange={setRange} />}
            />
          </div>
        </>
      )}

      <div className="pt-2.5 pb-4">
        <TransactionTable
          transactions={rows}
          page={page}
          pageSize={pageSize}
          total={total}
          onPageChange={setPage}
          onPageSizeChange={setPageSize}
          right={
            <Dropdown value={sort} options={['계약일 최신순', '거래금액 높은순', '전용면적순']} onChange={setSort} />
          }
        />
      </div>
    </AppShell>
  )
}
