import { Fragment, useEffect, useState, type ReactNode } from 'react'
import clsx from 'clsx'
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
  const [expandedIndex, setExpandedIndex] = useState<number | null>(null)

  useEffect(() => {
    setExpandedIndex(null)
  }, [transactions])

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
            {rows.map((tx, i) => {
              const expanded = expandedIndex === i
              return (
                <Fragment key={i}>
                  <tr className="border-t border-border-3">
                    <td className="whitespace-nowrap px-4 py-3 text-[12px] text-text-secondary">{tx.date}</td>
                    <td className="whitespace-nowrap px-4 py-3">
                      <div className="flex items-center gap-1.5">
                        <DealTag type={tx.type} />
                        {tx.cancelled && (
                          <span className="rounded bg-[#3a1f24] px-1.5 py-0.5 text-[10px] font-semibold text-accent-red">
                            해제
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-[12px] text-text-secondary">{tx.area}</td>
                    <td className="whitespace-nowrap px-4 py-3 text-[12px] text-text-secondary">{tx.floor}</td>
                    <td className="whitespace-nowrap px-4 py-3 text-[12px] text-text-secondary">{tx.deposit}</td>
                    <td className="whitespace-nowrap px-4 py-3 text-[12px] text-text-secondary">{tx.rent}</td>
                    <td className="whitespace-nowrap px-4 py-3 text-[12px] font-semibold text-[#e1e6ed]">{tx.amount}</td>
                    <td className="whitespace-nowrap px-4 py-3">
                      <button
                        type="button"
                        aria-label={expanded ? '상세 닫기' : '상세 보기'}
                        onClick={() => setExpandedIndex(expanded ? null : i)}
                      >
                        <img
                          src={rowChevron}
                          alt=""
                          className={clsx('size-3.5 opacity-70 transition-transform', expanded && 'rotate-90')}
                        />
                      </button>
                    </td>
                  </tr>
                  {expanded && (
                    <tr className="border-t border-border-3 bg-surface-3/60">
                      <td colSpan={columns.length} className="px-4 py-3 text-[11px] text-text-secondary">
                        {tx.type === '매매' ? (
                          <div className="flex flex-wrap gap-x-6 gap-y-1.5">
                            <span>
                              거래유형{' '}
                              <strong className="font-medium text-text-primary">{tx.dealingType ?? '미제공'}</strong>
                            </span>
                            <span>
                              해제 여부{' '}
                              <strong className="font-medium text-text-primary">
                                {tx.cancelled ? '해제됨' : '정상 거래'}
                              </strong>
                            </span>
                            {tx.cancelled && (
                              <span>
                                해제사유발생일{' '}
                                <strong className="font-medium text-text-primary">{tx.cancelledDate ?? '미제공'}</strong>
                              </span>
                            )}
                          </div>
                        ) : (
                          <div className="flex flex-wrap gap-x-6 gap-y-1.5">
                            <span>
                              계약구분{' '}
                              <strong className="font-medium text-text-primary">{tx.contractType ?? '미제공'}</strong>
                            </span>
                            <span>
                              계약기간{' '}
                              <strong className="font-medium text-text-primary">{tx.contractTerm ?? '미제공'}</strong>
                            </span>
                          </div>
                        )}
                      </td>
                    </tr>
                  )}
                </Fragment>
              )
            })}
          </tbody>
        </table>
      </div>
      {onPageChange && (
        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-t border-border-3 px-4 py-2.5">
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
