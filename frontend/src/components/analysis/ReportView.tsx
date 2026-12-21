import clsx from 'clsx'
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { Card, CardHeader } from '../ui/Card'
import { formatArea, formatDate, formatFloor, formatWon } from '../../utils/format'
import type {
  ChartBlock,
  ChartSeries,
  NotesBlock,
  Report,
  ReportBlock,
  StatItem,
  StatsBlock,
  TableBlock,
  ValueFormat,
} from '../../api/analysis'

/** 서버가 보낸 값을 형식에 맞춰 문자열로. 한국 시장 관례(상승 빨강, 하락 파랑)는 tone으로 따로 처리한다. */
function formatValue(value: unknown, fmt: ValueFormat): string {
  if (value == null || value === '') return '-'
  if (fmt === 'text') return String(value)
  if (fmt === 'date') return formatDate(String(value))
  const n = Number(value)
  if (Number.isNaN(n)) return String(value)
  switch (fmt) {
    case 'won':
      return formatWon(n)
    case 'pct':
      return `${n > 0 ? '+' : ''}${n.toFixed(1)}%`
    case 'pct_plain':
      return `${n.toFixed(1)}%`
    case 'rate':
      return `${n.toFixed(2)}%`
    case 'pp':
      return `${n > 0 ? '+' : ''}${n}%p`
    case 'count':
      return `${Number.isInteger(n) ? n.toLocaleString() : n.toFixed(1)}건`
    case 'floor':
      return formatFloor(n)
    case 'area':
      return formatArea(n)
    default:
      return String(value)
  }
}

function toneClass(tone: 'up' | 'down' | null | undefined) {
  if (tone === 'up') return 'text-accent-red'
  if (tone === 'down') return 'text-accent-blue'
  return null
}

function signTone(value: unknown, fmt: ValueFormat) {
  if ((fmt !== 'pct' && fmt !== 'pp') || value == null) return 'text-text-secondary'
  const n = Number(value)
  if (n > 0) return 'text-accent-red'
  if (n < 0) return 'text-accent-blue'
  return 'text-text-secondary'
}

const COLORS: Record<ChartSeries['color'], string> = {
  blue: '#60a5fa',
  teal: '#2dd4bf',
  amber: '#fbbf24',
  purple: '#a78bfa',
  gray: '#8995a8',
}
const TOOLTIP_STYLE = { background: '#10161f', border: '1px solid #393447', borderRadius: 6, fontSize: 11 }

function Stat({ item }: { item: StatItem }) {
  return (
    <div className="flex flex-col items-start rounded-lg border border-border-1 bg-surface-2 px-4 py-3.5">
      <div className="flex w-full items-center justify-between gap-2">
        <span className="text-[11px] text-text-secondary">{item.label}</span>
        {item.badge && (
          <span className="rounded border border-[#8b6d2a] px-1.5 py-px text-[10px] text-accent-amber">{item.badge}</span>
        )}
      </div>
      <p className={clsx('pt-2 text-[20px] font-semibold tracking-tight', toneClass(item.tone) ?? 'text-text-primary')}>
        {formatValue(item.value, item.format)}
      </p>
      {item.sub && <p className="pt-1.5 text-[11px] leading-[1.5] text-text-muted">{item.sub}</p>}
    </div>
  )
}

function StatsView({ block }: { block: StatsBlock }) {
  const cols =
    block.items.length >= 4
      ? 'grid-cols-2 md:grid-cols-4'
      : block.items.length === 3
        ? 'grid-cols-2 md:grid-cols-3'
        : 'grid-cols-2'
  return (
    <div className="flex flex-col gap-1.5">
      {block.purpose !== '매수 평가' && <p className="text-[12px] font-semibold text-text-secondary">{block.title}</p>}
      <div className={clsx('grid gap-2.5', cols)}>
        {block.items.map((item) => (
          <Stat key={item.label} item={item} />
        ))}
      </div>
    </div>
  )
}

function ChartView({ block }: { block: ChartBlock }) {
  const rows = new Map<string, Record<string, unknown>>()
  for (const s of block.series) {
    for (const p of s.points) {
      const row = rows.get(p.x) ?? { x: p.x }
      row[s.key] = p.y
      row[`${s.key}__low`] = p.low
      row[`${s.key}__count`] = p.count
      rows.set(p.x, row)
    }
  }
  const data = [...rows.values()].sort((a, b) => String(a.x).localeCompare(String(b.x)))
  if (data.length === 0) return null
  const hasRight = block.series.some((s) => s.axis === 'right')
  const fmtL = block.y_axes.left.format
  const fmtR = block.y_axes.right?.format ?? fmtL
  const fmtOf = (s: ChartSeries | undefined) => (s?.axis === 'right' ? fmtR : fmtL)
  const multi = block.series.length > 1
  const subtitle = block.subtitle
  return (
    <Card>
      <CardHeader
        eyebrow="CHART"
        title={block.title}
        right={subtitle ? <span className="text-[11px] text-text-tertiary">{subtitle}</span> : undefined}
      />
      <div className="h-[260px] w-full px-3 pb-2 pt-4">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
            <CartesianGrid stroke="#222a35" vertical={false} />
            <XAxis dataKey="x" tick={{ fill: '#635e72', fontSize: 10 }} axisLine={{ stroke: '#393447' }} tickLine={false} minTickGap={16} />
            <YAxis
              yAxisId="left"
              tick={{ fill: '#635e72', fontSize: 10 }}
              axisLine={false}
              tickLine={false}
              width={56}
              domain={['auto', 'auto']}
              tickFormatter={(v: number) => formatValue(v, fmtL)}
            />
            {hasRight && (
              <YAxis
                yAxisId="right"
                orientation="right"
                tick={{ fill: '#635e72', fontSize: 10 }}
                axisLine={false}
                tickLine={false}
                width={48}
                domain={fmtR === 'count' ? [0, 'auto'] : ['auto', 'auto']}
                tickFormatter={(v: number) => formatValue(v, fmtR)}
              />
            )}
            <Tooltip
              contentStyle={TOOLTIP_STYLE}
              labelStyle={{ color: '#8995a8' }}
              formatter={(value, name, item) => {
                const key = String(item.dataKey)
                const s = block.series.find((x) => x.key === key)
                const row = item.payload as Record<string, unknown>
                const count = row[`${key}__count`]
                const low = row[`${key}__low`]
                const extra = s?.kind === 'line' && count != null && fmtOf(s) !== 'count' ? ` (${count}건${low ? ', 표본 부족' : ''})` : ''
                return [`${formatValue(value, fmtOf(s))}${extra}`, String(name)]
              }}
            />
            {multi && <Legend wrapperStyle={{ fontSize: 11, color: '#8995a8' }} />}
            {block.reference_lines.map((r) => (
              <ReferenceLine
                key={r.label}
                yAxisId={r.axis}
                y={r.y}
                stroke="#fbbf24"
                strokeDasharray="4 4"
                label={{ value: r.label, fill: '#fbbf24', fontSize: 10, position: 'insideTopLeft' }}
              />
            ))}
            {block.series.map((s) =>
              s.kind === 'bar' ? (
                <Bar
                  key={s.key}
                  yAxisId={s.axis}
                  dataKey={s.key}
                  name={s.label}
                  fill={COLORS[s.color]}
                  fillOpacity={0.35}
                  maxBarSize={24}
                  radius={[2, 2, 0, 0]}
                  isAnimationActive={false}
                />
              ) : (
                <Line
                  key={s.key}
                  yAxisId={s.axis}
                  type="monotone"
                  dataKey={s.key}
                  name={s.label}
                  stroke={COLORS[s.color]}
                  strokeWidth={2}
                  connectNulls
                  isAnimationActive={false}
                  dot={(props: { cx?: number; cy?: number; payload?: Record<string, unknown>; index?: number }) => {
                    if (props.cx == null || props.cy == null || props.payload?.[s.key] == null) return <g key={props.index} />
                    const low = props.payload[`${s.key}__low`] === true
                    return (
                      <circle
                        key={props.index}
                        cx={props.cx}
                        cy={props.cy}
                        r={s.points.length > 40 ? 2 : 4}
                        fill={low ? '#10161f' : COLORS[s.color]}
                        stroke={COLORS[s.color]}
                        strokeWidth={2}
                      />
                    )
                  }}
                />
              ),
            )}
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      {block.footnote && <p className="px-4 pb-3 text-[11px] leading-[1.6] text-text-muted">{block.footnote}</p>}
    </Card>
  )
}

function TableView({ block }: { block: TableBlock }) {
  if (block.rows.length === 0) return null
  const template = { gridTemplateColumns: `repeat(${block.columns.length}, minmax(0, 1fr))` }
  return (
    <Card>
      <CardHeader
        eyebrow="TABLE"
        title={block.title}
        right={block.subtitle ? <span className="text-[11px] text-text-tertiary">{block.subtitle}</span> : undefined}
      />
      <div className="px-4 py-2">
        <div className="grid gap-2 border-b border-border-2 py-2 text-[10px] text-text-muted" style={template}>
          {block.columns.map((c) => (
            <span key={c.key} className={clsx(c.align === 'right' && 'text-right')}>
              {c.label}
            </span>
          ))}
        </div>
        {block.rows.map((row, i) => {
          const hl = (row._hl as string[] | undefined) ?? []
          return (
            <div key={i} className="grid gap-2 border-b border-border-3 py-2 text-[12px] last:border-0" style={template}>
              {block.columns.map((c) => (
                <span
                  key={c.key}
                  className={clsx(
                    c.align === 'right' && 'text-right',
                    hl.includes(c.key)
                      ? 'font-semibold text-accent-blue'
                      : c.format === 'pct'
                        ? signTone(row[c.key], c.format)
                        : c.format === 'won'
                          ? 'text-text-primary'
                          : 'text-text-secondary',
                  )}
                >
                  {formatValue(row[c.key], c.format)}
                </span>
              ))}
            </div>
          )
        })}
      </div>
      {block.footnote && <p className="px-4 pb-3 text-[11px] leading-[1.6] text-text-muted">{block.footnote}</p>}
    </Card>
  )
}

function NotesView({ block }: { block: NotesBlock }) {
  if (block.items.length === 0) return null
  return (
    <Card className="border-l-2 border-l-accent-amber">
      <p className="px-4 pt-3.5 text-[9px] font-bold tracking-[1.5px] text-text-muted">LIMITATIONS</p>
      <p className="px-4 pt-1 text-[13px] font-semibold text-text-primary">{block.title}</p>
      <ul className="flex list-disc flex-col gap-1.5 pb-4 pl-8 pr-4 pt-2.5">
        {block.items.map((n, i) => (
          <li key={i} className="text-[12px] leading-[1.7] text-text-secondary">
            {n}
          </li>
        ))}
      </ul>
    </Card>
  )
}

function BlockView({ block }: { block: ReportBlock }) {
  switch (block.type) {
    case 'stats':
      return <StatsView block={block} />
    case 'chart':
      return <ChartView block={block} />
    case 'table':
      return <TableView block={block} />
    case 'notes':
      return <NotesView block={block} />
    default:
      return null // 서버가 새 블록 종류를 추가해도 화면이 깨지지 않도록 모르는 블록은 건너뛴다
  }
}

/** 연속된 half 블록 2개는 한 줄에 나란히, 짝이 없으면 전체 너비로 그린다. */
function layout(blocks: ReportBlock[]): ReportBlock[][] {
  const rows: ReportBlock[][] = []
  for (let i = 0; i < blocks.length; i++) {
    const b = blocks[i]
    const next = blocks[i + 1]
    if (b.width === 'half' && next?.width === 'half') {
      rows.push([b, next])
      i++
    } else {
      rows.push([b])
    }
  }
  return rows
}

export function ReportView({ report }: { report: Report }) {
  if (report.blocks.length === 0) return null
  return (
    <div className="flex flex-col gap-2.5">
      <div className="flex items-center justify-between pt-1">
        <p className="text-[9px] font-bold tracking-[1.5px] text-text-muted">REPORT · 코드로 계산한 지표</p>
        {report.header && <p className="text-[11px] text-text-muted">{report.header.replace(/-/g, '.')}</p>}
      </div>
      {layout(report.blocks).map((row) =>
        row.length === 2 ? (
          <div key={row[0].id} className="grid grid-cols-1 gap-2.5 md:grid-cols-2">
            {row.map((b) => (
              <BlockView key={b.id} block={b} />
            ))}
          </div>
        ) : (
          <BlockView key={row[0].id} block={row[0]} />
        ),
      )}
    </div>
  )
}
