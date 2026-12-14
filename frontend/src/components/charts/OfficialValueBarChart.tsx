import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis } from 'recharts'
import type { OfficialValuePoint } from '../../types'
import { Card, CardHeader } from '../ui/Card'

export function OfficialValueBarChart({
  data,
  compact = false,
}: {
  data: OfficialValuePoint[]
  compact?: boolean
}) {
  return (
    <Card className="flex h-full flex-col">
      <CardHeader eyebrow="OFFICIAL VALUE" title="공시가격 추이" right={<span className="text-[11px] text-text-tertiary">연 1회 공시</span>} />
      <div className={compact ? 'h-[160px] w-full px-3 pb-3 pt-2' : 'h-[300px] w-full px-4 pb-4 pt-3'}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 16, right: 8, bottom: 0, left: 0 }}>
            <XAxis dataKey="year" tick={{ fill: '#635e72', fontSize: 10 }} axisLine={{ stroke: '#393447' }} tickLine={false} />
            <Tooltip
              cursor={{ fill: 'rgba(167,139,250,0.08)' }}
              contentStyle={{ background: '#10161f', border: '1px solid #393447', borderRadius: 6, fontSize: 11 }}
              labelStyle={{ color: '#8995a8' }}
              formatter={(_value, _name, item) => [(item.payload as OfficialValuePoint).display, '공시가격']}
            />
            <defs>
              <linearGradient id="officialGradient" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#ae96fa" />
                <stop offset="100%" stopColor="#604a97" />
              </linearGradient>
            </defs>
            <Bar
              dataKey="value"
              name="공시가격"
              fill="url(#officialGradient)"
              fillOpacity={0.85}
              radius={[3, 3, 0, 0]}
              maxBarSize={50}
              isAnimationActive={false}
            />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </Card>
  )
}
