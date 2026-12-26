import { useEffect, useState } from 'react'
import clsx from 'clsx'
import { AdminShell } from '../components/AdminShell'
import { AdminIcon } from '../components/AdminIcon'
import { getExternalApis, testExternalApi, type ExternalApiStat, type ExternalApiTestResult } from '../api/adminApi'
import { formatDateTime } from '../format'
import type { JobKind } from '../types'

// rematch(재매칭)와 cleanup(정리)는 외부 API 호출이 아니라 내부 작업이라 이 페이지 목록에서 뺀다.
type ExternalApiKind = Exclude<JobKind, 'rematch' | 'cleanup'>

const API_NAMES: Record<ExternalApiKind, string> = {
  sale: '국토교통부 아파트 매매 실거래가 API',
  rent: '국토교통부 아파트 전월세 실거래가 API',
  complex_list: '국토교통부 공동주택 단지 목록 API',
  complex_info: '국토교통부 공동주택 기본정보 API',
  official_price: '브이월드 공동주택가격 속성정보 API',
}

const API_PROVIDER: Record<ExternalApiKind, string> = {
  sale: 'MINISTRY OF LAND',
  rent: 'MINISTRY OF LAND',
  complex_list: 'MINISTRY OF LAND',
  complex_info: 'MINISTRY OF LAND',
  official_price: 'VWORLD',
}

const ALL_KINDS: ExternalApiKind[] = ['sale', 'rent', 'complex_list', 'complex_info', 'official_price']

export function ApiPage() {
  const [stats, setStats] = useState<Record<string, ExternalApiStat>>({})
  const [loading, setLoading] = useState(true)
  const [testing, setTesting] = useState<ExternalApiKind | null>(null)
  const [testResults, setTestResults] = useState<Record<string, ExternalApiTestResult>>({})

  const load = () => {
    setLoading(true)
    getExternalApis()
      .then((res) => setStats(Object.fromEntries(res.apis.map((a) => [a.kind, a]))))
      .finally(() => setLoading(false))
  }

  useEffect(load, [])

  const runTest = async (kind: ExternalApiKind) => {
    setTesting(kind)
    try {
      const result = await testExternalApi(kind)
      setTestResults((prev) => ({ ...prev, [kind]: result }))
    } finally {
      setTesting(null)
      load()
    }
  }

  const statList = Object.values(stats)
  const totalCalls = statList.reduce((sum, s) => sum + s.totalCalls, 0)
  const totalSuccess = statList.reduce((sum, s) => sum + s.successCalls, 0)
  const avgLatency = statList.length ? Math.round(statList.reduce((sum, s) => sum + (s.avgLatencyMs ?? 0), 0) / statList.length) : null

  if (loading && statList.length === 0) {
    return (
      <AdminShell title="API 관리" description="외부 공공데이터 API의 호출 지표와 연결 상태를 관리합니다.">
        <p className="py-10 text-center text-[13px] text-text-tertiary">불러오는 중...</p>
      </AdminShell>
    )
  }

  return (
    <AdminShell title="API 관리" description="외부 공공데이터 API의 호출 지표와 연결 상태를 관리합니다.">
      <div className="mb-2.5 grid grid-cols-2 max-md:[&>*:nth-child(odd)]:border-l-0 max-md:[&>*:nth-child(n+3)]:border-t md:grid-cols-4 rounded-lg border border-border-1 bg-surface-2">
        <div className="p-3.5">
          <span className="block text-[10px] text-[#6c788b]">집계된 API 종류</span>
          <strong className="mt-1 block text-[21px] font-semibold text-text-primary">{statList.length}</strong>
          <small className="mt-1 block text-[10px] text-[#606b7d]">/ {ALL_KINDS.length}종</small>
        </div>
        <div className="border-l border-border-1 p-3.5">
          <span className="block text-[10px] text-[#6c788b]">전체 호출</span>
          <strong className="mt-1 block text-[21px] font-semibold text-text-primary">{totalCalls.toLocaleString()}</strong>
          <small className="mt-1 block text-[10px] text-[#606b7d]">수집 이력 누적</small>
        </div>
        <div className="border-l border-border-1 p-3.5">
          <span className="block text-[10px] text-[#6c788b]">전체 성공률</span>
          <strong className="mt-1 block text-[21px] font-semibold text-text-primary">{totalCalls > 0 ? `${((totalSuccess / totalCalls) * 100).toFixed(1)}%` : '-'}</strong>
          <small className="mt-1 block text-[10px] text-[#606b7d]">실패 {(totalCalls - totalSuccess).toLocaleString()}회</small>
        </div>
        <div className="border-l border-border-1 p-3.5">
          <span className="block text-[10px] text-[#6c788b]">평균 응답 시간</span>
          <strong className="mt-1 block text-[21px] font-semibold text-text-primary">{avgLatency != null ? `${avgLatency}ms` : '-'}</strong>
          <small className="mt-1 block text-[10px] text-[#606b7d]">호출 로그 기준</small>
        </div>
      </div>

      <div className="grid gap-2.5">
        {ALL_KINDS.map((kind) => {
          const stat = stats[kind]
          const result = testResults[kind]
          return (
            <article key={kind} className="overflow-hidden rounded-lg border border-border-1 bg-surface-2">
              <div className="flex items-center gap-2.5 border-b border-border-1 p-[18px]">
                <div className="grid size-[38px] place-items-center rounded-md border border-[#31547b] bg-[#192b40] text-[12px] font-bold text-[#7fb4f5]">
                  API
                </div>
                <div className="flex-1">
                  <span className="block text-[9px] tracking-wide text-[#5e697c]">{API_PROVIDER[kind]}</span>
                  <strong className="mt-1 block text-[13px] text-text-primary">{API_NAMES[kind]}</strong>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-y-3 px-[18px] py-3.5 max-md:[&>*:nth-child(odd)]:border-l-0 max-md:[&>*:nth-child(odd)]:pl-0 md:grid-cols-4">
                <div>
                  <span className="block text-[10px] text-[#657184]">마지막 호출</span>
                  <strong className="mt-1.5 block text-[12px] font-medium text-[#aeb7c4]">{stat ? formatDateTime(stat.lastCalledAt) : '호출 기록 없음'}</strong>
                </div>
                <div className="border-l border-border-1 pl-3.5">
                  <span className="block text-[10px] text-[#657184]">평균 응답</span>
                  <strong className="mt-1.5 block text-[12px] font-medium text-[#aeb7c4]">{stat?.avgLatencyMs != null ? `${stat.avgLatencyMs}ms` : '-'}</strong>
                </div>
                <div className="border-l border-border-1 pl-3.5">
                  <span className="block text-[10px] text-[#657184]">성공 호출</span>
                  <strong className="mt-1.5 block text-[12px] font-medium text-[#aeb7c4]">{stat?.successCalls.toLocaleString() ?? 0}</strong>
                </div>
                <div className="border-l border-border-1 pl-3.5">
                  <span className="block text-[10px] text-[#657184]">실패 호출</span>
                  <strong className="mt-1.5 block text-[12px] font-medium text-[#aeb7c4]">{stat?.failedCalls.toLocaleString() ?? 0}</strong>
                </div>
              </div>
              {result && (
                <div
                  className={clsx(
                    'mx-[18px] mb-3.5 rounded-md border px-2.5 py-2 text-[10px]',
                    result.ok ? 'border-[#24584b] bg-[#15312b] text-[#34d399]' : 'border-[#63313a] bg-[#321b22] text-accent-red',
                  )}
                >
                  테스트 결과: {result.ok ? '연결 성공' : '연결 실패'} · HTTP {result.httpStatus ?? '-'} · {result.latencyMs}ms
                </div>
              )}
              <div className="flex justify-end gap-1.5 border-t border-border-1 bg-surface-4 px-[18px] py-2.5">
                <button
                  type="button"
                  disabled={testing === kind}
                  onClick={() => runTest(kind)}
                  className="flex h-[35px] min-w-[124px] items-center justify-center gap-1.5 rounded-md border border-[#3b6088] text-[11px] text-[#86b6ef] disabled:opacity-55"
                >
                  {testing === kind ? (
                    <span className="size-3 animate-spin rounded-full border-[1.5px] border-white/30 border-t-white" />
                  ) : (
                    <AdminIcon name="refresh" size={16} />
                  )}
                  {testing === kind ? '연결 확인 중...' : 'API 연결 테스트'}
                </button>
              </div>
            </article>
          )
        })}
      </div>
    </AdminShell>
  )
}
