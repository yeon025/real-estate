import type { ReactNode } from 'react'
import type { Transaction } from '../../types'
import { Card, CardHeader } from './Card'
import { DealTag } from './Badge'
import chevronDown from '../../assets/icons/chevron-down.svg'
import rowChevron from '../../assets/icons/row-chevron.svg'

const columns = ['계약일', '거래 유형', '전용면적', '층', '보증금', '월세', '거래금액', '']
const PAGE_SIZE_OPTIONS = [10, 20, 50, 100]

interface TransactionTableProps {
  transactions: Transaction[]
  page?: number
  pageSize?: number
  total?: number
  onPageChange?: (page: number) => void
  onPageSizeChange?: (size: number) => void
  right?: ReactNode
}

export function TransactionTable({
  transactions,
  page = 1,
  pageSize = 10,
  total,
  onPageChange,
  onPageSizeChange,
  right,
}: TransactionTableProps) {
  const rows = transactions
  const totalPages = Math.max(1, Math.ceil((total ?? transactions.length) / pageSize))

  return (
    <Card className="overflow-hidden">
      <CardHeader eyebrow="RECENT TRANSACTIONS" title="최근 실거래 내역" right={right} />
      <div className="scroll-hover overflow-x-auto">
        <table className="w-full border-collapse text-left">
          <thead>
            <tr className="bg-surface-3">
              {columns.map((col) => (
                <th
                  key={col}
                  className="whitespace-nowrap px-4 py-2.5 text-[10px] font-semibold uppercase tracking-wide text-text-muted"
                >
                  {col}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((tx, i) => (
              <tr key={i} className="border-t border-border-3">
                <td className="whitespace-nowrap px-4 py-3 text-[12px] text-text-secondary">{tx.date}</td>
                <td className="whitespace-nowrap px-4 py-3">
                  <DealTag type={tx.type} />
                </td>
                <td className="whitespace-nowrap px-4 py-3 text-[12px] text-text-secondary">{tx.area}</td>
                <td className="whitespace-nowrap px-4 py-3 text-[12px] text-text-secondary">{tx.floor}</td>
                <td className="whitespace-nowrap px-4 py-3 text-[12px] text-text-secondary">{tx.deposit}</td>
                <td className="whitespace-nowrap px-4 py-3 text-[12px] text-text-secondary">{tx.rent}</td>
                <td className="whitespace-nowrap px-4 py-3 text-[12px] font-semibold text-[#e1e6ed]">{tx.amount}</td>
                <td className="whitespace-nowrap px-4 py-3">
                  <button type="button" aria-label="상세 보기">
                    <img src={rowChevron} alt="" className="size-3.5 opacity-70" />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {onPageChange && (
        <div className="flex items-center justify-between border-t border-border-3 px-4 py-2.5">
          <div className="flex items-center gap-2">
            <span className="text-[11px] text-text-tertiary">페이지당</span>
            <div className="relative">
              <select
                className="h-[26px] appearance-none rounded border border-border-4 bg-surface-3 py-0 pl-2.5 pr-6 text-[11px] text-[#a0aabc] outline-none"
                value={pageSize}
                onChange={(e) => onPageSizeChange?.(Number(e.target.value))}
              >
                {PAGE_SIZE_OPTIONS.map((opt) => (
                  <option key={opt} value={opt}>
                    {opt}개
                  </option>
                ))}
              </select>
              <img src={chevronDown} alt="" className="pointer-events-none absolute right-2 top-1/2 w-2.5 h-1.5 -translate-y-1/2 opacity-70" />
            </div>
          </div>
          <div className="flex items-center gap-3 text-[11px] text-text-tertiary">
            <button type="button" disabled={page <= 1} onClick={() => onPageChange(page - 1)} className="disabled:opacity-40">
              이전
            </button>
            <span>
              {page} / {totalPages}
            </span>
            <button type="button" disabled={page >= totalPages} onClick={() => onPageChange(page + 1)} className="disabled:opacity-40">
              다음
            </button>
          </div>
        </div>
      )}
    </Card>
  )
}
