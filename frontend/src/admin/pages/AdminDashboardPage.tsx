import { useEffect, useState } from 'react'
import { AdminShell } from '../components/AdminShell'
import { StatusCard } from '../components/StatusCard'
import { FreshnessTable, type FreshnessRow } from '../components/FreshnessTable'
import { SystemHealth, type SystemHealthItem } from '../components/SystemHealth'
import { HistoryTable } from '../components/HistoryTable'
import { getDatasets, getExternalApis, getJobs, type DatasetsResponse, type ExternalApiStat } from '../api/adminApi'
import { formatDateTime } from '../format'
import { DATASET_GROUP_META } from '../meta'
import type { JobSummary } from '../types'

export function AdminDashboardPage() {
  const [datasets, setDatasets] = useState<DatasetsResponse | null>(null)
  const [apis, setApis] = useState<ExternalApiStat[]>([])
  const [latestJob, setLatestJob] = useState<JobSummary | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    Promise.all([getDatasets(), getExternalApis(), getJobs({ size: 1 })])
      .then(([d, a, j]) => {
        setDatasets(d)
        setApis(a.apis)
        setLatestJob(j.items[0] ?? null)
      })
      .finally(() => setLoading(false))
  }, [])

  if (loading || !datasets) {
    return (
      <AdminShell title="관리자 대시보드" description="전체 데이터 수집 상태와 시스템 운영 현황을 확인합니다.">
        <p className="py-10 text-center text-[13px] text-text-tertiary">불러오는 중...</p>
      </AdminShell>
    )
  }

  const totalCalls = apis.reduce((sum, a) => sum + a.totalCalls, 0)
  const totalSuccess = apis.reduce((sum, a) => sum + a.successCalls, 0)
  const successRate = totalCalls > 0 ? ((totalSuccess / totalCalls) * 100).toFixed(1) : '-'
  const avgLatency = apis.length ? Math.round(apis.reduce((sum, a) => sum + (a.avgLatencyMs ?? 0), 0) / apis.length) : null

  const freshnessRows: FreshnessRow[] = [
    { label: DATASET_GROUP_META.sale.label, color: DATASET_GROUP_META.sale.color, count: `${datasets.sale.storedCount.toLocaleString()}건`, range: datasets.sale.rangeFrom ? `${datasets.sale.rangeFrom} ~ ${datasets.sale.rangeTo}` : '-', updated: formatDateTime(datasets.sale.lastCollectedAt) },
    { label: DATASET_GROUP_META.rent.label, color: DATASET_GROUP_META.rent.color, count: `${datasets.rent.storedCount.toLocaleString()}건`, range: datasets.rent.rangeFrom ? `${datasets.rent.rangeFrom} ~ ${datasets.rent.rangeTo}` : '-', updated: formatDateTime(datasets.rent.lastCollectedAt) },
    { label: DATASET_GROUP_META.complex.label, color: DATASET_GROUP_META.complex.color, count: `${datasets.complex.storedCount.toLocaleString()}건`, range: '-', updated: formatDateTime(datasets.complex.lastCollectedAt) },
  ]

  const healthItems: SystemHealthItem[] = [
    { label: 'PostgreSQL', detail: '관리자 API 응답 정상', value: '연결됨', ok: true },
    {
      label: '공공데이터 API',
      detail: `${apis.length}개 종류 연동`,
      value: totalCalls > 0 ? `${totalSuccess}/${totalCalls} 성공` : '호출 기록 없음',
      ok: totalCalls === 0 || totalSuccess === totalCalls,
    },
    {
      label: '최근 수집 작업',
      detail: latestJob ? `#${latestJob.id} · ${formatDateTime(latestJob.requestedAt)}` : '기록 없음',
      value: latestJob ? { success: '성공', warning: '일부 실패', failed: '실패', previewed: '미반영' }[latestJob.state] : '-',
      ok: latestJob ? latestJob.state !== 'failed' : true,
    },
  ]

  return (
    <AdminShell title="관리자 대시보드" description="전체 데이터 수집 상태와 시스템 운영 현황을 확인합니다.">
      <div className="mb-2.5 grid grid-cols-1 gap-2.5 md:grid-cols-3">
        <StatusCard
          color={DATASET_GROUP_META.sale.color}
          label={DATASET_GROUP_META.sale.label}
          value={`${datasets.sale.storedCount.toLocaleString()}건`}
          primaryLabel="수집 범위"
          primary={datasets.sale.rangeFrom ? `${datasets.sale.rangeFrom} ~ ${datasets.sale.rangeTo}` : '-'}
          secondaryLabel="마지막 수집"
          secondary={formatDateTime(datasets.sale.lastCollectedAt)}
        />
        <StatusCard
          color={DATASET_GROUP_META.rent.color}
          label={DATASET_GROUP_META.rent.label}
          value={`${datasets.rent.storedCount.toLocaleString()}건`}
          primaryLabel="수집 범위"
          primary={datasets.rent.rangeFrom ? `${datasets.rent.rangeFrom} ~ ${datasets.rent.rangeTo}` : '-'}
          secondaryLabel="마지막 수집"
          secondary={formatDateTime(datasets.rent.lastCollectedAt)}
        />
        <StatusCard
          icon="api"
          color="#34D399"
          label="외부 API 상태"
          value={totalCalls > 0 ? `${successRate}%` : '호출 기록 없음'}
          primaryLabel="호출 성공률"
          primary={totalCalls > 0 ? `${totalSuccess}/${totalCalls}` : '-'}
          secondaryLabel="평균 응답"
          secondary={avgLatency != null ? `${avgLatency}ms` : '-'}
        />
      </div>
      <div className="mb-2.5 grid grid-cols-1 gap-2.5 xl:grid-cols-[minmax(0,2.25fr)_minmax(270px,0.75fr)]">
        <FreshnessTable rows={freshnessRows} />
        <SystemHealth items={healthItems} />
      </div>
      <HistoryTable compact />
    </AdminShell>
  )
}
