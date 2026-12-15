import { AdminPanel, AdminPanelHead } from './AdminPanel'

export interface FreshnessRow {
  label: string
  color: string
  count: string
  range: string
  updated: string
}

export function FreshnessTable({ rows }: { rows: FreshnessRow[] }) {
  return (
    <AdminPanel>
      <AdminPanelHead eyebrow="DATA FRESHNESS" title="데이터 갱신 현황" />
      <div className="scroll-hover overflow-x-auto">
        <table className="w-full min-w-[588px] border-collapse text-[11px]">
          <thead>
            <tr>
              {['데이터 종류', '전체 건수', '수집 범위', '마지막 수집'].map((h) => (
                <th key={h} className="whitespace-nowrap bg-[#111721] px-[16px] py-2.5 text-left text-[10px] font-semibold text-[#5d697b]">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.label} className="hover:bg-[#19212c]">
                <td className="h-[48px] whitespace-nowrap border-t border-[#222a35] px-[16px] text-[#b4bdca]">
                  <span className="flex items-center gap-1.5 font-medium">
                    <i className="size-1.5 rounded-full shadow-[0_0_6px_currentColor]" style={{ background: row.color, color: row.color }} />
                    {row.label}
                  </span>
                </td>
                <td className="h-[48px] whitespace-nowrap border-t border-[#222a35] px-[16px] text-[#8b96a7]">{row.count}</td>
                <td className="h-[48px] whitespace-nowrap border-t border-[#222a35] px-[16px] text-[#8b96a7]">{row.range}</td>
                <td className="h-[48px] whitespace-nowrap border-t border-[#222a35] px-[16px] text-[#8b96a7]">{row.updated}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </AdminPanel>
  )
}
