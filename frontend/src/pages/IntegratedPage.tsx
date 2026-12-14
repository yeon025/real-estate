import { useEffect, useState } from 'react'
import { AppShell } from '../components/layout/AppShell'
import { FilterBar } from '../components/ui/FilterBar'
import { Dropdown } from '../components/ui/Dropdown'
import { PriceLineChart } from '../components/charts/PriceLineChart'
import { Card, CardHeader } from '../components/ui/Card'
import { monthlyPrices as mockMonthlyPrices } from '../data/mock'
import { useApartment } from '../context/ApartmentContext'
import { getAreas, getMonthly, getOfficialPriceHistory, getOfficialPriceUnits, getTransactions } from '../api/endpoints'
import { formatWon } from '../utils/format'
import type { ApiMonthlyPoint, ApiOfficialPriceHistoryPoint, ApiTransaction, MonthlyPricePoint } from '../types'
import swapIcon from '../assets/icons/swap.svg'

function buildPriceChartData(salePoints: ApiMonthlyPoint[], jeonsePoints: ApiMonthlyPoint[]): MonthlyPricePoint[] {
  const months = Array.from(new Set([...salePoints.map((p) => p.month), ...jeonsePoints.map((p) => p.month)])).sort()
  const saleMap = new Map(salePoints.map((p) => [p.month, p.avgAmount]))
  const jeonseMap = new Map(jeonsePoints.map((p) => [p.month, p.avgAmount]))
  const mockConvertedMap = new Map(mockMonthlyPrices.map((p) => [p.month, p.monthlyDeposit]))
  return months.map((month) => ({
    month,
    sale: saleMap.get(month) ?? null,
    jeonse: jeonseMap.get(month) ?? null,
    monthlyDeposit: mockConvertedMap.get(month) ?? null,
  }))
}

export function IntegratedPage() {
  const { selected } = useApartment()
  const [area, setArea] = useState('전체')
  const [areaOptions, setAreaOptions] = useState<string[]>(['전체'])
  const [period, setPeriod] = useState('최근 1년')
  const [sort, setSort] = useState('계약일 최신순')

  const [latestSale, setLatestSale] = useState<ApiTransaction | undefined>()
  const [latestJeonse, setLatestJeonse] = useState<ApiTransaction | undefined>()
  const [latestMonthly, setLatestMonthly] = useState<ApiTransaction | undefined>()
  const [priceChartData, setPriceChartData] = useState<MonthlyPricePoint[]>([])
  const [officialHistory, setOfficialHistory] = useState<ApiOfficialPriceHistoryPoint[]>([])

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

    Promise.all([
      getTransactions(selected.id, '매매', 1, 1),
      getTransactions(selected.id, '전세', 1, 1),
      getTransactions(selected.id, '월세', 1, 1),
      getMonthly(selected.id, '매매'),
      getMonthly(selected.id, '전세'),
      getOfficialPriceUnits(selected.id).catch(() => ({ year: null, units: [] })),
    ]).then(async ([sale, jeonse, monthly, monthlySale, monthlyJeonse, officialUnits]) => {
      if (cancelled) return
      setLatestSale(sale.items[0])
      setLatestJeonse(jeonse.items[0])
      setLatestMonthly(monthly.items[0])
      setPriceChartData(buildPriceChartData(monthlySale.points, monthlyJeonse.points))

      const firstUnit = officialUnits.units[0]
      const history = firstUnit ? (await getOfficialPriceHistory(selected.id, firstUnit.dongNm, firstUnit.hoNm)).history : []
      if (cancelled) return
      setOfficialHistory(history)
    })

    return () => {
      cancelled = true
    }
  }, [selected?.id])

  if (!selected) return null

  const jeonseRatio =
    latestSale?.amount && latestJeonse?.deposit ? ((latestJeonse.deposit / latestSale.amount) * 100).toFixed(2) : null
  const latestOfficial = officialHistory[officialHistory.length - 1]

  return (
    <AppShell>
      <div className="pb-2 pt-1">
        <p className="text-[9px] font-bold tracking-[1.5px] text-[#5987bd]">INTEGRATED ANALYTICS</p>
        <h1 className="pt-1.5 text-[24px] font-semibold text-text-primary">통합 가격 분석</h1>
        <p className="pt-1 text-[12px] text-text-tertiary">동일 전용면적 기준의 거래 데이터를 한 화면에서 비교합니다.</p>
      </div>

      <FilterBar>
        <Dropdown label="전용면적" value={area} options={areaOptions} onChange={setArea} />
        <Dropdown
          label="조회 기간"
          value={period}
          options={['최근 3개월', '최근 6개월', '최근 1년', '최근 3년', '최근 5년', '전체']}
          onChange={setPeriod}
        />
        <Dropdown label="정렬 기준" value={sort} options={['계약일 최신순', '거래금액 높은순']} onChange={setSort} />
      </FilterBar>

      <div className="flex items-center gap-5 rounded-lg border border-border-1 bg-surface-2 px-4.5 py-4">
        <div>
          <p className="pb-1 text-[11px] text-text-tertiary">매매가</p>
          <p className="text-[18px] font-bold text-text-primary">{formatWon(latestSale?.amount)}</p>
        </div>
        <img src={swapIcon} alt="" className="size-[18px]" />
        <div>
          <p className="pb-1 text-[11px] text-text-tertiary">전세 보증금</p>
          <p className="text-[18px] font-bold text-text-primary">{formatWon(latestJeonse?.deposit)}</p>
        </div>
        <div className="flex flex-1 justify-end">
          <div className="border-l border-[#2d3542] pl-5">
            <p className="pb-1 text-[11px] text-text-tertiary">전세가율</p>
            <p className="text-[18px] font-bold text-accent-teal">{jeonseRatio ? `${jeonseRatio}%` : '-'}</p>
          </div>
        </div>
        <div>
          <p className="pb-1 text-[11px] text-text-tertiary">월세</p>
          <p className="text-[18px] font-bold text-text-primary">
            {latestMonthly ? `${formatWon(latestMonthly.deposit)} / ${latestMonthly.rent ?? 0}만` : '-'}
          </p>
        </div>
      </div>

      <PriceLineChart data={priceChartData} />

      <div className="grid grid-cols-2 gap-2.5 pb-4">
        <Card>
          <CardHeader eyebrow="RENT DETAIL" title="월세 보증금 · 월세 분리 분석" />
          <div className="grid grid-cols-2">
            <div className="flex flex-col p-4.5">
              <span className="pb-1 text-[11px] text-text-tertiary">평균 보증금</span>
              <span className="text-[22px] font-bold text-text-primary">1억 8,300만</span>
              <span className="pt-1.5 text-[11px] font-bold text-accent-red">+1.2%</span>
            </div>
            <div className="flex flex-col border-l border-border-1 p-4.5">
              <span className="pb-1 text-[11px] text-text-tertiary">평균 월세</span>
              <span className="text-[22px] font-bold text-text-primary">283만원</span>
              <span className="pt-1.5 text-[11px] font-bold text-accent-red">+3.1%</span>
            </div>
          </div>
        </Card>

        <Card className="bg-gradient-to-br from-[#191925] to-[#171725]">
          <CardHeader eyebrow="OFFICIAL VALUE · SEPARATE BASIS" title={latestOfficial ? `${latestOfficial.year}년 공시가격` : '공시가격'} />
          <div className="flex items-end justify-between p-5">
            <p className="text-[26px] font-bold text-[#c6b7ff]">{latestOfficial ? formatWon(latestOfficial.value) : '데이터 없음'}</p>
            {latestOfficial?.changePct != null && (
              <p className="text-[11px] text-[#746d84]">
                전년 대비 <span className="font-bold text-accent-red">{latestOfficial.changePct > 0 ? '+' : ''}{latestOfficial.changePct}%</span>
              </p>
            )}
          </div>
        </Card>
      </div>
    </AppShell>
  )
}
