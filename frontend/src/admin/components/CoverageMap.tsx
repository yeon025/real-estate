import { useState } from 'react'
import { SEOUL_DISTRICT_SHAPES, SEOUL_MAP_VIEWBOX } from '../data/seoulMap'
import type { CoverageDistrict } from '../api/adminApi'
import { cellStyle, datasetOf, formatYm, FRESHNESS_BUCKETS, type CoverageMetric } from '../coverage'
import { formatCount, formatDateTime } from '../format'
import { DATASET_GROUP_META } from '../meta'
import type { DatasetGroup } from '../types'

interface Props {
  districts: Map<string, CoverageDistrict>
  group: DatasetGroup
  metric: CoverageMetric
  selected: string | null
  onSelect: (code: string) => void
}

export function CoverageMap({ districts, group, metric, selected, onSelect }: Props) {
  const [hover, setHover] = useState<{ code: string; x: number; y: number } | null>(null)
  const color = DATASET_GROUP_META[group].color
  const maxCount = Math.max(1, ...[...districts.values()].map((d) => datasetOf(d, group)?.storedCount ?? 0))
  const { width, height } = SEOUL_MAP_VIEWBOX

  const hovered = hover ? SEOUL_DISTRICT_SHAPES.find((s) => s.code === hover.code) : null
  const hoveredData = hover ? datasetOf(districts.get(hover.code), group) : undefined

  return (
    <div className="relative">
      <svg viewBox={`0 0 ${width} ${height}`} className="mx-auto block w-full max-w-[640px]" role="img" aria-label="서울 구별 수집 현황 지도">
        <defs>
          <pattern id="coverage-empty" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
            <rect width="6" height="6" fill="#161d28" />
            <line x1="0" y1="0" x2="0" y2="6" stroke="#2a3340" strokeWidth="2" />
          </pattern>
        </defs>
        {SEOUL_DISTRICT_SHAPES.map((shape) => {
          const d = districts.get(shape.code)
          const style = cellStyle(d, group, metric, maxCount)
          const failed = datasetOf(d, group)?.lastJob?.state === 'failed'
          const isSelected = selected === shape.code
          return (
            <path
              key={shape.code}
              d={shape.path}
              fill={style.empty ? 'url(#coverage-empty)' : color}
              fillOpacity={style.empty ? 1 : style.t}
              stroke={isSelected ? '#f3f4f6' : failed ? '#f04452' : '#0b0e14'}
              strokeWidth={isSelected || failed ? 2 : 1}
              className="cursor-pointer outline-none transition-[fill-opacity] hover:brightness-125"
              onClick={() => onSelect(shape.code)}
              onMouseMove={(e) => {
                const box = e.currentTarget.ownerSVGElement?.parentElement?.getBoundingClientRect()
                if (box) setHover({ code: shape.code, x: e.clientX - box.left, y: e.clientY - box.top })
              }}
              onMouseLeave={() => setHover(null)}
            />
          )
        })}
        {SEOUL_DISTRICT_SHAPES.map((shape) => (
          <text
            key={shape.code}
            x={shape.cx}
            y={shape.cy}
            textAnchor="middle"
            dominantBaseline="middle"
            className="pointer-events-none select-none fill-[#e5e9f0] text-[10px] font-medium [paint-order:stroke] stroke-[#0b0e14] [stroke-width:3px]"
          >
            {shape.name}
          </text>
        ))}
      </svg>

      {hover && hovered && (
        <div
          className="pointer-events-none absolute z-10 min-w-[170px] rounded-md border border-border-4 bg-surface-3 p-2.5 text-[11px] shadow-lg"
          style={{ left: Math.min(hover.x + 14, 420), top: hover.y + 14 }}
        >
          <strong className="block text-[12px] text-text-primary">{hovered.name}</strong>
          {hoveredData && hoveredData.storedCount > 0 ? (
            <dl className="mt-1.5 space-y-0.5 text-[#8b96a7]">
              <div>저장 {formatCount(hoveredData.storedCount)}건</div>
              {hoveredData.rangeFrom && <div>기간 {formatYm(hoveredData.rangeFrom)} ~ {formatYm(hoveredData.rangeTo)}</div>}
              <div>마지막 수집 {formatDateTime(hoveredData.lastCollectedAt)}</div>
            </dl>
          ) : (
            <p className="mt-1.5 text-[#8b96a7]">저장된 데이터 없음</p>
          )}
          {hoveredData?.lastJob?.state === 'failed' && <p className="mt-1 text-accent-red">마지막 수집 시도 실패</p>}
        </div>
      )}

      <MapLegend color={color} metric={metric} maxCount={maxCount} />
    </div>
  )
}

function MapLegend({ color, metric, maxCount }: { color: string; metric: CoverageMetric; maxCount: number }) {
  const swatch = (opacity: number) => <i className="inline-block size-3 rounded-sm" style={{ background: color, opacity }} />
  return (
    <div className="mt-3 flex flex-wrap items-center justify-center gap-x-4 gap-y-1.5 text-[10px] text-[#6c788b]">
      <span className="flex items-center gap-1.5">
        <i className="inline-block size-3 rounded-sm border border-border-4" style={{ background: 'repeating-linear-gradient(45deg,#161d28 0 2px,#2a3340 2px 4px)' }} />
        데이터 없음
      </span>
      {metric === 'count' && (
        <span className="flex items-center gap-1.5">
          0 {swatch(0.2)}{swatch(0.45)}{swatch(0.7)}{swatch(1)} {formatCount(maxCount)}건
        </span>
      )}
      {metric === 'freshness' &&
        FRESHNESS_BUCKETS.map((b) => (
          <span key={b.label} className="flex items-center gap-1.5">
            {swatch(b.t)} {b.label}
          </span>
        ))}
      <span className="flex items-center gap-1.5">
        <i className="inline-block size-3 rounded-sm border-2 border-accent-red" /> 마지막 수집 실패
      </span>
    </div>
  )
}
