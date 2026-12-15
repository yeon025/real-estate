import { useEffect, useState } from 'react'
import { AppShell } from '../components/layout/AppShell'
import { MetricCard } from '../components/ui/MetricCard'
import { PriceLineChart } from '../components/charts/PriceLineChart'
import { VolumeBarChart } from '../components/charts/VolumeBarChart'
import { OfficialValueBarChart } from '../components/charts/OfficialValueBarChart'
import { TransactionTable } from '../components/ui/TransactionTable'
import { MarketSignalCard } from '../components/MarketSignalCard'
import { useApartment } from '../context/ApartmentContext'
import { getMonthly, getOfficialPriceHistory, getOfficialPriceUnits, getTransactions } from '../api/endpoints'
import { formatArea, formatDate, formatFloor, formatWon } from '../utils/format'
import { RANGE_TO_PERIOD } from '../utils/period'
import type {
  ApiMonthlyPoint,
  ApiOfficialPriceHistoryPoint,
  ApiTransaction,
  DealType,
  MonthlyPricePoint,
  MonthlyVolumePoint,
  OfficialValuePoint,
  Transaction,
} from '../types'

function toDisplayTransaction(tx: ApiTransaction): Transaction {
  return {
    date: formatDate(tx.date),
    type: tx.type,
    area: formatArea(tx.area),
    floor: formatFloor(tx.floor),
    deposit: tx.deposit != null ? formatWon(tx.deposit) : '-',
    rent: tx.rent != null ? `${tx.rent}만` : '-',
    amount: tx.amount != null ? formatWon(tx.amount) : '-',
  }
}

function buildSummaryCard(label: string, dot: string, kind: DealType, tx: ApiTransaction | undefined, saleType: string | null) {
  if (!tx) {
    const meta = kind === '매매' && saleType === '임대' ? '임대 전용 단지라 매매 거래가 없음' : '수집된 실거래가 없음'
    return { label, value: '데이터 없음', meta, dot }
  }
  const dateFloor = `${formatDate(tx.date)} · ${formatFloor(tx.floor)}`
  if (kind === '매매') return { label, value: formatWon(tx.amount), meta: dateFloor, dot }
  if (kind === '전세') return { label, value: formatWon(tx.deposit), meta: dateFloor, dot }
  return { label, value: `${formatWon(tx.deposit)} / ${tx.rent ?? 0}만`, meta: dateFloor, dot }
}

function buildOfficialCard(unitHistory: ApiOfficialPriceHistoryPoint[]) {
  const latest = unitHistory[unitHistory.length - 1]
  if (!latest) {
    return { label: '공동주택 공시가격', value: '데이터 없음', meta: '수집된 공시가격 없음', dot: 'bg-accent-purple' }
  }
  return {
    label: `${latest.year}년 공동주택 공시가격`,
    value: formatWon(latest.value),
    meta: latest.changePct != null ? `전년 대비 ${latest.changePct > 0 ? '+' : ''}${latest.changePct}%` : `${latest.year}년 기준`,
    dot: 'bg-accent-purple',
    gradient: true,
  }
}

function buildPriceChartData(
  salePoints: ApiMonthlyPoint[],
  jeonsePoints: ApiMonthlyPoint[],
  monthlyDepositPoints: ApiMonthlyPoint[],
): MonthlyPricePoint[] {
  const months = Array.from(
    new Set([...salePoints.map((p) => p.month), ...jeonsePoints.map((p) => p.month), ...monthlyDepositPoints.map((p) => p.month)]),
  ).sort()
  const saleMap = new Map(salePoints.map((p) => [p.month, p.avgAmount]))
  const jeonseMap = new Map(jeonsePoints.map((p) => [p.month, p.avgAmount]))
  const monthlyDepositMap = new Map(monthlyDepositPoints.map((p) => [p.month, p.avgAmount]))
  return months.map((month) => ({
    month,
    sale: saleMap.get(month) ?? null,
    jeonse: jeonseMap.get(month) ?? null,
    monthlyDeposit: monthlyDepositMap.get(month) ?? null,
  }))
}

export function DashboardPage() {
  const { selected } = useApartment()
  const [range, setRange] = useState('1Y')

  const [loading, setLoading] = useState(true)
  const [summary, setSummary] = useState<ReturnType<typeof buildSummaryCard>[]>([])
  const [priceChartData, setPriceChartData] = useState<MonthlyPricePoint[]>([])
  const [volumeByType, setVolumeByType] = useState<Record<DealType, MonthlyVolumePoint[]>>({ 매매: [], 전세: [], 월세: [] })
  const [recentTx, setRecentTx] = useState<Transaction[]>([])
  const [officialCard, setOfficialCard] = useState(buildOfficialCard([]))
  const [officialChartData, setOfficialChartData] = useState<OfficialValuePoint[]>([])

  const period = RANGE_TO_PERIOD[range] ?? '전체'
  const filters = { area: null, period }

  useEffect(() => {
    if (!selected) return
    let cancelled = false
    setLoading(true)

    Promise.all([
      getTransactions(selected.id, '매매', 1, 10, filters),
      getTransactions(selected.id, '전세', 1, 10, filters),
      getTransactions(selected.id, '월세', 1, 10, filters),
      getMonthly(selected.id, '매매', filters),
      getMonthly(selected.id, '전세', filters),
      getMonthly(selected.id, '월세', filters),
      getMonthly(selected.id, '월세', filters, 'deposit'),
      getOfficialPriceUnits(selected.id).catch(() => ({ year: null, units: [] })),
    ])
      .then(async ([sale, jeonse, monthly, monthlySale, monthlyJeonse, monthlyMonthly, monthlyMonthlyDeposit, officialUnits]) => {
        if (cancelled) return

        const firstUnit = officialUnits.units[0]
        const unitHistory = firstUnit
          ? (await getOfficialPriceHistory(selected.id, firstUnit.dongNm, firstUnit.hoNm)).history
          : []
        if (cancelled) return
        setOfficialCard(buildOfficialCard(unitHistory))
        setOfficialChartData(unitHistory.slice(-6).map((h) => ({ year: h.year, value: h.value, display: formatWon(h.value) })))

        setSummary([
          buildSummaryCard('최근 매매 실거래가', 'bg-accent-blue', '매매', sale.items[0], selected.saleType),
          buildSummaryCard('최근 전세 보증금', 'bg-accent-teal', '전세', jeonse.items[0], selected.saleType),
          buildSummaryCard('최근 보증금/월세', 'bg-accent-amber', '월세', monthly.items[0], selected.saleType),
        ])

        setPriceChartData(buildPriceChartData(monthlySale.points, monthlyJeonse.points, monthlyMonthlyDeposit.points))

        setVolumeByType({
          매매: monthlySale.points.map((p) => ({ month: p.month, volume: p.volume })),
          전세: monthlyJeonse.points.map((p) => ({ month: p.month, volume: p.volume })),
          월세: monthlyMonthly.points.map((p) => ({ month: p.month, volume: p.volume })),
        })

        const merged = [...sale.items, ...jeonse.items, ...monthly.items]
          .sort((a, b) => b.date.localeCompare(a.date))
          .slice(0, 7)
          .map(toDisplayTransaction)
        setRecentTx(merged)
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })

    return () => {
      cancelled = true
    }
  }, [selected?.id, period])

  if (!selected) return <AppShell>{null}</AppShell>

  return (
    <AppShell>
      <div className="pt-1">
        <div className="flex items-center gap-2">
          <span className="rounded border border-[#225d58] bg-[#163330] px-1.5 py-1 text-[10px] text-[#43d9c3]">분석 중</span>
        </div>
        <h1 className="pt-2 text-[24px] font-semibold tracking-tight text-text-primary">{selected.name}</h1>
        <div className="flex items-center gap-2 pt-1.5 text-[12px] text-text-secondary">
          <span>{selected.dong}</span>
          <span className="size-0.5 rounded-full bg-[#4d5868]" />
          <span>{selected.units}</span>
          <span className="size-0.5 rounded-full bg-[#4d5868]" />
          <span>{selected.built}년 준공</span>
        </div>
      </div>

      <div className="grid grid-cols-4 gap-2.5 pt-4">
        {loading
          ? Array.from({ length: 3 }).map((_, i) => <MetricCard key={i} label="불러오는 중..." value="-" dot="bg-[#3e495a]" />)
          : summary.map((card) => <MetricCard key={card.label} {...card} />)}
        <MetricCard {...officialCard} />
      </div>

      <div className="grid grid-cols-[1fr_280px] gap-2.5 pt-2.5">
        <PriceLineChart title="가격 추이" data={priceChartData} range={range} onRangeChange={setRange} />
        <MarketSignalCard />
      </div>

      <div className="grid grid-cols-[1fr_280px] gap-2.5 pt-2.5">
        <VolumeBarChart dataByType={volumeByType} />
        <OfficialValueBarChart data={officialChartData} compact />
      </div>

      <div className="pt-2.5 pb-4">
        <TransactionTable transactions={recentTx} />
      </div>
    </AppShell>
  )
}
