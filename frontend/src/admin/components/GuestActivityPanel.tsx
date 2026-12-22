import { AdminPanel, AdminPanelHead } from './AdminPanel'
import type { GuestsSummary } from '../api/adminApi'

export function GuestActivityPanel({ data }: { data: GuestsSummary }) {
  const maxCount = Math.max(1, ...data.dailyTrend.map((d) => d.count))

  return (
    <AdminPanel className="overflow-hidden">
      <AdminPanelHead eyebrow="GUEST ACTIVITY" title="게스트 호출 추이 (최근 30일)" />
      <div className="p-[18px]">
        {data.dailyTrend.length === 0 ? (
          <p className="py-6 text-center text-[12px] text-[#5f6a7c]">최근 30일간 게스트 호출 기록이 없습니다.</p>
        ) : (
          <div className="flex h-[88px] items-end gap-[3px]">
            {data.dailyTrend.map((d) => (
              <div
                key={d.date}
                className="min-w-[4px] flex-1 rounded-sm bg-[#2f527d]"
                style={{ height: `${Math.max(4, (d.count / maxCount) * 100)}%` }}
                title={`${d.date} · ${d.count}건`}
              />
            ))}
          </div>
        )}
      </div>
      <div className="scroll-hover overflow-x-auto border-t border-[#252e3b]">
        <table className="w-full min-w-[280px] border-collapse text-[11px]">
          <thead>
            <tr>
              {['IP 해시(일부)', '호출 건수'].map((h) => (
                <th key={h} className="whitespace-nowrap bg-[#111721] px-[16px] py-2.5 text-left text-[10px] font-semibold text-[#5d697b]">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.topIpHashes.length === 0 && (
              <tr>
                <td colSpan={2} className="h-[48px] border-t border-[#222a35] text-center text-[#5f6a7c]">
                  기록 없음
                </td>
              </tr>
            )}
            {data.topIpHashes.map((row) => (
              <tr key={row.ipHashPrefix} className="hover:bg-[#19212c]">
                <td className="h-[40px] whitespace-nowrap border-t border-[#222a35] px-[16px] font-mono text-[#8b96a7]">{row.ipHashPrefix}…</td>
                <td className="h-[40px] whitespace-nowrap border-t border-[#222a35] px-[16px] text-[#8b96a7]">{row.count.toLocaleString()}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </AdminPanel>
  )
}
