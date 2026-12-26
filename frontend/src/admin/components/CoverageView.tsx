import { useEffect, useMemo, useState } from 'react'
import clsx from 'clsx'
import { AdminPanel, AdminPanelHead } from './AdminPanel'
import { CoverageDetail } from './CoverageDetail'
import { CoverageMap } from './CoverageMap'
import { getCoverageSummary, type CoverageDistrict, type CoverageSummary } from '../api/adminApi'
import { datasetOf, formatYm, METRIC_LABEL, type CoverageMetric } from '../coverage'
import { formatCount, formatDateTime } from '../format'
import { DATASET_GROUP_META } from '../meta'
import { REGION_SIDO } from '../regionCodes'
import type { DatasetGroup } from '../types'

const SEOUL = REGION_SIDO.find((s) => s.code === '11000')!.districts
const GROUPS: DatasetGroup[] = ['sale', 'rent', 'complex']

type SortKey = 'name' | 'sale' | 'rent' | 'complex' | 'last'

function Segmented<T extends string | number>({ value, options, onChange }: { value: T; options: { value: T; label: string; disabled?: boolean }[]; onChange: (v: T) => void }) {
  return (
    <div className="inline-flex overflow-hidden rounded border border-border-4">
      {options.map((o) => (
        <button
          key={String(o.value)}
          type="button"
          disabled={o.disabled}
          onClick={() => onChange(o.value)}
          className={clsx(
            'h-[29px] px-3 text-[11px] disabled:cursor-not-allowed disabled:opacity-40',
            value === o.value ? 'bg-[#1d2c42] text-accent-blue' : 'bg-surface-3 text-[#8b96a7] hover:bg-[#19212c]',
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  )
}

function lastCollected(d: CoverageDistrict | undefined): string | null {
  const times = GROUPS.map((g) => datasetOf(d, g)?.lastCollectedAt).filter((t): t is string => !!t)
  return times.length ? times.reduce((a, b) => (a > b ? a : b)) : null
}

export function CoverageView() {
  const [group, setGroup] = useState<DatasetGroup>('sale')
  const [metric, setMetric] = useState<CoverageMetric>('count')
  const [summary, setSummary] = useState<CoverageSummary | null>(null)
  const [error, setError] = useState(false)
  const [selected, setSelected] = useState<string | null>(null)
  const [sort, setSort] = useState<{ key: SortKey; desc: boolean }>({ key: 'name', desc: false })
  const [refresh, setRefresh] = useState(0)

  useEffect(() => {
    let cancelled = false
    setError(false)
    getCoverageSummary()
      .then((res) => !cancelled && setSummary(res))
      .catch(() => !cancelled && setError(true))
    return () => {
      cancelled = true
    }
  }, [refresh])

  const byCode = useMemo(() => new Map((summary?.districts ?? []).map((d) => [d.sggCd, d])), [summary])
  const stats = useMemo(() => {
    const out = {} as Record<DatasetGroup, { total: number; districts: number; latest: string | null }>
    for (const g of GROUPS) {
      const list = SEOUL.map((s) => datasetOf(byCode.get(s.code), g)).filter((d) => d && d.storedCount > 0)
      out[g] = {
        total: list.reduce((n, d) => n + (d?.storedCount ?? 0), 0),
        districts: list.length,
        latest: g === 'complex' ? null : list.map((d) => d?.rangeTo ?? '').reduce((a, b) => (a > b ? a : b), '') || null,
      }
    }
    return out
  }, [byCode])

  const missing = SEOUL.filter((s) => !(datasetOf(byCode.get(s.code), group)?.storedCount))
  const failed = SEOUL.filter((s) => datasetOf(byCode.get(s.code), group)?.lastJob?.state === 'failed')

  const rows = useMemo(() => {
    const value = (code: string, name: string): string | number => {
      const d = byCode.get(code)
      switch (sort.key) {
        case 'name': return name
        case 'last': return lastCollected(d) ?? ''
        default: return datasetOf(d, sort.key)?.storedCount ?? 0
      }
    }
    return [...SEOUL].sort((a, b) => {
      const x = value(a.code, a.name)
      const y = value(b.code, b.name)
      const r = x < y ? -1 : x > y ? 1 : 0
      return sort.desc ? -r : r
    })
  }, [byCode, sort])

  if (error) return <p className="py-10 text-center text-[13px] text-accent-red">수집 현황을 불러오지 못했습니다.</p>
  if (!summary) return <p className="py-10 text-center text-[13px] text-text-tertiary">불러오는 중...</p>

  const toggleSort = (key: SortKey) => setSort((s) => (s.key === key ? { key, desc: !s.desc } : { key, desc: key !== 'name' }))
  const arrow = (key: SortKey) => (sort.key === key ? (sort.desc ? ' ▼' : ' ▲') : '')
  const th = 'cursor-pointer whitespace-nowrap bg-[#111721] px-[14px] py-2.5 text-left text-[10px] font-semibold text-[#5d697b] hover:text-[#8b96a7]'
  const td = 'h-[40px] whitespace-nowrap border-t border-[#222a35] px-[14px]'

  return (
    <div className="space-y-2.5">
      <div className="grid grid-cols-1 gap-2.5 md:grid-cols-3">
        {GROUPS.map((g) => (
          <div key={g} className="rounded-lg border border-border-1 bg-surface-2 p-3.5">
            <span className="flex items-center gap-1.5 text-[11px] text-[#8b96a7]">
              <i className="size-1.5 rounded-full" style={{ background: DATASET_GROUP_META[g].color }} />
              {DATASET_GROUP_META[g].label}
            </span>
            <strong className="mt-1.5 block text-[21px] font-semibold text-text-primary">{formatCount(stats[g].total)}건</strong>
            <small className="mt-1 block text-[11px] text-[#606b7d]">
              수집된 구 {stats[g].districts}/{SEOUL.length}
              {stats[g].latest ? ` · 최신 ${formatYm(stats[g].latest)}` : ''}
            </small>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 gap-2.5 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
        <AdminPanel>
          <AdminPanelHead
            eyebrow="SEOUL COVERAGE"
            title="서울 구별 수집 현황"
            right={
              <div className="flex flex-wrap gap-1.5">
                <Segmented value={group} onChange={setGroup} options={GROUPS.map((g) => ({ value: g, label: g === 'complex' ? '단지' : DATASET_GROUP_META[g].label.replace(' 실거래가', '') }))} />
                <Segmented value={metric} onChange={setMetric} options={(Object.keys(METRIC_LABEL) as CoverageMetric[]).map((m) => ({ value: m, label: METRIC_LABEL[m] }))} />
                <button type="button" onClick={() => setRefresh((n) => n + 1)} className="h-[29px] rounded border border-border-4 bg-surface-3 px-2.5 text-[11px] text-[#8b96a7] hover:bg-[#19212c]">
                  새로고침
                </button>
              </div>
            }
          />
          <div className="p-[18px]">
            <CoverageMap districts={byCode} group={group} metric={metric} selected={selected} onSelect={setSelected} />
          </div>
        </AdminPanel>

        <div className="space-y-2.5">
          {selected ? (
            <CoverageDetail
              code={selected}
              district={byCode.get(selected)}
              toYm={summary.toYm}
              onClose={() => setSelected(null)}
              onCleaned={() => setRefresh((n) => n + 1)}
            />
          ) : (
            <AdminPanel>
              <AdminPanelHead eyebrow="ATTENTION" title={`${DATASET_GROUP_META[group].label} 확인 필요`} />
              <div className="space-y-4 p-[18px] text-[12px]">
                <div>
                  <span className="mb-1.5 block text-[10px] font-bold tracking-wide text-[#647085]">데이터 없음 {missing.length}곳</span>
                  {missing.length === 0 ? (
                    <p className="text-[#6c788b]">모든 구에 데이터가 있습니다.</p>
                  ) : (
                    <div className="flex flex-wrap gap-1.5">
                      {missing.map((s) => (
                        <button key={s.code} type="button" onClick={() => setSelected(s.code)} className="rounded border border-border-4 px-1.5 py-1 text-[11px] text-[#8b96a7] hover:bg-[#19212c]">
                          {s.name}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
                <div>
                  <span className="mb-1.5 block text-[10px] font-bold tracking-wide text-[#647085]">마지막 수집 실패 {failed.length}곳</span>
                  {failed.length === 0 ? (
                    <p className="text-[#6c788b]">실패한 구가 없습니다.</p>
                  ) : (
                    <div className="flex flex-wrap gap-1.5">
                      {failed.map((s) => (
                        <button key={s.code} type="button" onClick={() => setSelected(s.code)} className="rounded border border-[#63313a] px-1.5 py-1 text-[11px] text-accent-red hover:bg-[#321b22]">
                          {s.name}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
                <p className="text-[11px] text-[#5f6a7c]">지도에서 구를 누르면 월별 저장 현황과 최근 작업을 볼 수 있습니다.</p>
              </div>
            </AdminPanel>
          )}
        </div>
      </div>

      <AdminPanel className="overflow-hidden">
        <AdminPanelHead eyebrow="DISTRICT TABLE" title="구별 저장 현황" />
        <div className="scroll-hover overflow-x-auto">
          <table className="w-full min-w-[860px] border-collapse text-[11px]">
            <thead>
              <tr>
                <th className={th} onClick={() => toggleSort('name')}>구{arrow('name')}</th>
                <th className={th} onClick={() => toggleSort('sale')}>매매 건수{arrow('sale')}</th>
                <th className={th}>매매 기간</th>
                <th className={th} onClick={() => toggleSort('rent')}>전월세 건수{arrow('rent')}</th>
                <th className={th}>전월세 기간</th>
                <th className={th} onClick={() => toggleSort('complex')}>단지{arrow('complex')}</th>
                <th className={th} onClick={() => toggleSort('last')}>마지막 수집{arrow('last')}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((s) => {
                const d = byCode.get(s.code)
                const range = (g: 'sale' | 'rent') => {
                  const ds = datasetOf(d, g)
                  return ds?.rangeFrom ? `${formatYm(ds.rangeFrom)} ~ ${formatYm(ds.rangeTo)}` : '-'
                }
                const count = (g: DatasetGroup) => {
                  const ds = datasetOf(d, g)
                  return ds && ds.storedCount > 0 ? <span className="text-[#aeb7c4]">{ds.storedCount.toLocaleString()}</span> : <span className="text-[#5f6a7c]">없음</span>
                }
                const anyFailed = GROUPS.some((g) => datasetOf(d, g)?.lastJob?.state === 'failed')
                return (
                  <tr key={s.code} onClick={() => setSelected(s.code)} className={clsx('cursor-pointer hover:bg-[#19212c]', selected === s.code && 'bg-[#182538]')}>
                    <td className={clsx(td, 'font-medium text-[#b4bdca]')}>
                      {s.name}
                      {anyFailed && <i className="ml-1.5 inline-block size-1.5 rounded-full bg-accent-red align-middle" title="마지막 수집 실패" />}
                    </td>
                    <td className={td}>{count('sale')}</td>
                    <td className={clsx(td, 'text-[#8b96a7]')}>{range('sale')}</td>
                    <td className={td}>{count('rent')}</td>
                    <td className={clsx(td, 'text-[#8b96a7]')}>{range('rent')}</td>
                    <td className={td}>{count('complex')}</td>
                    <td className={clsx(td, 'text-[#8b96a7]')}>{formatDateTime(lastCollected(d))}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </AdminPanel>
    </div>
  )
}
