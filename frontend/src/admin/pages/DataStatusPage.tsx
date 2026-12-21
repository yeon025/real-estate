import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { AdminShell } from '../components/AdminShell'
import { AdminIcon } from '../components/AdminIcon'
import { FreshnessTable, type FreshnessRow } from '../components/FreshnessTable'
import { getDatasets, type DatasetsResponse } from '../api/adminApi'
import { formatDateTime } from '../format'
import { DATASET_GROUP_META } from '../meta'
import type { DatasetGroup } from '../types'

export function DataStatusPage() {
  const navigate = useNavigate()
  const [datasets, setDatasets] = useState<DatasetsResponse | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    getDatasets()
      .then(setDatasets)
      .finally(() => setLoading(false))
  }, [])

  if (loading || !datasets) {
    return (
      <AdminShell title="데이터 현황" description="데이터셋별 저장 건수와 최신성을 확인합니다.">
        <p className="py-10 text-center text-[13px] text-text-tertiary">불러오는 중...</p>
      </AdminShell>
    )
  }

  const cards: { kind: DatasetGroup; stored: string; range: string; lastRun: string }[] = [
    { kind: 'sale', stored: `${datasets.sale.storedCount.toLocaleString()}건`, range: datasets.sale.rangeFrom ? `${datasets.sale.rangeFrom} ~ ${datasets.sale.rangeTo}` : '수집된 데이터 없음', lastRun: formatDateTime(datasets.sale.lastCollectedAt) },
    { kind: 'rent', stored: `${datasets.rent.storedCount.toLocaleString()}건`, range: datasets.rent.rangeFrom ? `${datasets.rent.rangeFrom} ~ ${datasets.rent.rangeTo}` : '수집된 데이터 없음', lastRun: formatDateTime(datasets.rent.lastCollectedAt) },
    { kind: 'complex', stored: `${datasets.complex.storedCount.toLocaleString()}건`, range: '-', lastRun: formatDateTime(datasets.complex.lastCollectedAt) },
  ]

  const freshnessRows: FreshnessRow[] = cards.map((c) => ({
    label: DATASET_GROUP_META[c.kind].label,
    color: DATASET_GROUP_META[c.kind].color,
    count: c.stored,
    range: c.range,
    updated: c.lastRun,
  }))

  return (
    <AdminShell title="데이터 현황" description="데이터셋별 저장 건수와 최신성을 확인합니다.">
      <div className="mb-4">
        <span className="text-[10px] font-bold tracking-[1.4px] text-[#5d91cf]">DATASET STATUS</span>
        <h2 className="mt-1.5 text-[22px] font-semibold text-text-primary">데이터셋 운영 현황</h2>
        <p className="mt-1 text-[12px] text-[#6e7a8c]">실제 저장된 데이터 건수와 수집 범위, 마지막 수집 시각입니다 (자동 수집 스케줄러는 없음 — 수집은 "데이터 수집" 화면에서 수동으로 실행합니다).</p>
      </div>

      <div className="mb-2.5 grid grid-cols-1 gap-2.5 md:grid-cols-3">
        {cards.map((c) => (
          <article key={c.kind} className="overflow-hidden rounded-lg border border-border-1 bg-surface-2">
            <div className="flex items-center gap-2.5 border-b border-[#28313d] p-[18px]">
              <div className="grid size-[38px] place-items-center rounded-md" style={{ background: `${DATASET_GROUP_META[c.kind].color}21`, color: DATASET_GROUP_META[c.kind].color }}>
                <AdminIcon name="database" />
              </div>
              <div className="flex-1">
                <span className="block text-[9px] tracking-wide text-[#5d687a]">STORED DATASET</span>
                <strong className="mt-1 block text-[13px] text-text-primary">{DATASET_GROUP_META[c.kind].label}</strong>
              </div>
            </div>
            <div className="px-[18px] py-3.5">
              <span className="block text-[10px] text-[#616d80]">저장 데이터</span>
              <strong className="mt-1.5 block whitespace-nowrap text-[14px] font-medium text-[#aeb7c4]">{c.stored}</strong>
              <div className="mt-2.5 grid grid-cols-2 gap-2 border-t border-[#252d38] pt-2.5">
                <div>
                  <span className="block text-[10px] text-[#616d80]">수집 범위</span>
                  <strong className="mt-1 block whitespace-nowrap text-[11px] font-medium text-[#aeb7c4]">{c.range}</strong>
                </div>
                <div>
                  <span className="block text-[10px] text-[#616d80]">마지막 수집</span>
                  <strong className="mt-1 block whitespace-nowrap text-[11px] font-medium text-[#aeb7c4]">{c.lastRun}</strong>
                </div>
              </div>
            </div>
            <button
              type="button"
              onClick={() => navigate('/admin/collect')}
              className="mx-3 my-3 flex h-[37px] w-[calc(100%-24px)] items-center justify-center gap-1.5 rounded-md border border-[#344255] text-[11px] text-[#89b9f3] hover:border-[#5486bf] hover:bg-[#182538]"
            >
              <AdminIcon name="download" size={16} /> 데이터 수집으로 이동
            </button>
          </article>
        ))}
      </div>
      <FreshnessTable rows={freshnessRows} />
    </AdminShell>
  )
}
