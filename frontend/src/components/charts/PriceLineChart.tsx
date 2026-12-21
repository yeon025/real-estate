import { useState } from 'react'
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { MonthlyPricePoint } from '../../types'
import { Card, CardHeader } from '../ui/Card'
import { LegendToggle } from '../ui/PillTabs'
import { PillTabs } from '../ui/PillTabs'

function formatEok(value: number) {
  return `${Math.round(value / 10000)}억`
}

function formatEokFull(value: number) {
  const eok = Math.floor(value / 10000)
  const man = Math.round(value % 10000)
  if (eok === 0) return `${man.toLocaleString()}만`
  if (man === 0) return `${eok}억`
  return `${eok}억 ${man.toLocaleString()}만`
}

function TooltipCard({ active, payload, label }: any) {
  const entries = payload?.filter((p: any) => p.value != null) ?? []
  if (!active || !entries.length) return null
  return (
    <div className="rounded-md border border-[#3a4656] bg-[#10161ff0] p-2.5 text-[11px] shadow-xl">
      <p className="pb-1.5 text-text-secondary">{label}</p>
      {entries.map((p: any) => (
        <div key={p.dataKey} className="flex items-center justify-between gap-4">
          <span className="flex items-center gap-1 text-text-secondary">
            <span className="size-1.5 rounded-full" style={{ backgroundColor: p.color }} />
            {p.name}
          </span>
          <span className="font-bold text-text-primary">{formatEokFull(p.value)}</span>
        </div>
      ))}
    </div>
  )
}

export function PriceLineChart({
  title = '가격 추이',
  data,
  range: controlledRange,
  onRangeChange,
}: {
  title?: string
  data: MonthlyPricePoint[]
  range?: string
  onRangeChange?: (range: string) => void
}) {
  const [internalRange, setInternalRange] = useState('1Y')
  const range = controlledRange ?? internalRange
  const handleRangeChange = onRangeChange ?? setInternalRange
  const [visible, setVisible] = useState({ sale: true, jeonse: true, monthly: true })

  return (
    <Card className="flex flex-col">
      <CardHeader
        eyebrow="PRICE CHART"
        title={title}
        right={<PillTabs options={['6M', '1Y', '3Y', '5Y', '10Y']} value={range} onChange={handleRangeChange} />}
      />
      <div className="flex flex-wrap items-center justify-between gap-y-1.5 px-4 py-2.5">
        <div className="flex items-center gap-1.5">
          <LegendToggle color="#60a5fa" label="매매" active={visible.sale} onToggle={() => setVisible((v) => ({ ...v, sale: !v.sale }))} />
          <LegendToggle color="#2dd4bf" label="전세" active={visible.jeonse} onToggle={() => setVisible((v) => ({ ...v, jeonse: !v.jeonse }))} />
          <LegendToggle color="#fbbf24" label="월세" active={visible.monthly} onToggle={() => setVisible((v) => ({ ...v, monthly: !v.monthly }))} />
        </div>
        <div className="flex items-center gap-2">
          <span className="text-[10px] text-text-muted">단위: 만원</span>
        </div>
      </div>
      <div className="h-[300px] w-full px-2 pb-2">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ top: 10, right: 16, bottom: 0, left: 0 }}>
            <CartesianGrid stroke="#222a35" vertical={false} />
            <XAxis dataKey="month" tick={{ fill: '#647084', fontSize: 11 }} axisLine={{ stroke: '#293441' }} tickLine={false} />
            <YAxis
              tickFormatter={formatEok}
              tick={{ fill: '#647084', fontSize: 11 }}
              axisLine={false}
              tickLine={false}
              width={36}
            />
            <Tooltip content={<TooltipCard />} />
            {visible.sale && (
              <Line
                type="monotone"
                name="매매"
                dataKey="sale"
                stroke="#60a5fa"
                strokeWidth={2}
                dot={false}
                activeDot={{ r: 4 }}
                isAnimationActive={false}
                connectNulls
              />
            )}
            {visible.jeonse && (
              <Line
                type="monotone"
                name="전세"
                dataKey="jeonse"
                stroke="#2dd4bf"
                strokeWidth={2}
                dot={false}
                isAnimationActive={false}
                connectNulls
              />
            )}
            {visible.monthly && (
              <Line
                type="monotone"
                name="월세"
                dataKey="monthlyDeposit"
                stroke="#fbbf24"
                strokeWidth={1.5}
                strokeDasharray="4 3"
                dot={false}
                isAnimationActive={false}
                connectNulls
              />
            )}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </Card>
  )
}
