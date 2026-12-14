import { useState } from 'react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis } from 'recharts'
import type { DealType, MonthlyVolumePoint } from '../../types'
import { SERIES } from '../../data/mock'
import { Card, CardHeader } from '../ui/Card'
import clsx from 'clsx'

export function VolumeBarChart({ dataByType }: { dataByType: Record<DealType, MonthlyVolumePoint[]> }) {
  const [deal, setDeal] = useState<DealType>('매매')

  return (
    <Card className="flex h-full flex-col">
      <CardHeader
        eyebrow="VOLUME"
        title="월별 거래량"
        right={
          <div className="flex gap-1">
            {(['매매', '전세', '월세'] as const).map((opt) => (
              <button
                key={opt}
                type="button"
                onClick={() => setDeal(opt)}
                className={clsx(
                  'rounded px-2 py-1 text-[11px]',
                  deal === opt ? 'bg-[#253448] text-[#b7d6ff]' : 'text-text-tertiary',
                )}
              >
                {opt}
              </button>
            ))}
          </div>
        }
      />
      <div className="h-[160px] w-full px-3 pb-3 pt-2">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={dataByType[deal]} margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
            <CartesianGrid stroke="#222a35" vertical={false} />
            <XAxis dataKey="month" tick={{ fill: '#596578', fontSize: 10 }} axisLine={{ stroke: '#303947' }} tickLine={false} />
            <Tooltip
              cursor={{ fill: 'rgba(96,165,250,0.08)' }}
              contentStyle={{ background: '#10161f', border: '1px solid #293441', borderRadius: 6, fontSize: 11 }}
              labelStyle={{ color: '#8995a8' }}
            />
            <Bar
              dataKey="volume"
              name="거래량"
              fill={SERIES[deal].color}
              fillOpacity={0.7}
              radius={[2, 2, 0, 0]}
              maxBarSize={40}
              isAnimationActive={false}
            />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </Card>
  )
}
