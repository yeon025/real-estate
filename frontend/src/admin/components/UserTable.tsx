import { useEffect, useState } from 'react'
import clsx from 'clsx'
import { AdminPanel, AdminPanelHead } from './AdminPanel'
import { getUsers, type AdminUserRow } from '../api/adminApi'
import { formatDateTime } from '../format'

export function UserTable() {
  const [q, setQ] = useState('')
  const [role, setRole] = useState<'all' | 'admin' | 'user'>('all')
  const [users, setUsers] = useState<AdminUserRow[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    const timer = setTimeout(() => {
      getUsers({ q: q.trim() || undefined, role: role === 'all' ? undefined : role })
        .then((res) => {
          if (!cancelled) setUsers(res.items)
        })
        .finally(() => {
          if (!cancelled) setLoading(false)
        })
    }, 250)
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [q, role])

  return (
    <AdminPanel className="overflow-hidden">
      <AdminPanelHead
        eyebrow="USERS"
        title="사용자 목록"
        right={
          <div className="flex gap-1.5">
            <input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="이메일 검색"
              className="h-[29px] w-[160px] rounded border border-border-4 bg-surface-3 px-2 text-[11px] text-[#a0aabc] outline-none placeholder:text-[#5d697b]"
            />
            <select
              value={role}
              onChange={(e) => setRole(e.target.value as 'all' | 'admin' | 'user')}
              className="h-[29px] min-w-[90px] rounded border border-border-4 bg-surface-3 px-2 text-[11px] text-[#a0aabc] outline-none"
            >
              <option value="all">전체 역할</option>
              <option value="admin">관리자</option>
              <option value="user">일반 사용자</option>
            </select>
          </div>
        }
      />
      <div className="scroll-hover overflow-x-auto">
        <table className="w-full min-w-[720px] border-collapse text-[11px]">
          <thead>
            <tr>
              {['이메일', '이름', '역할', '가입일', '관심 아파트', '활성 단지'].map((h) => (
                <th key={h} className="whitespace-nowrap bg-[#111721] px-[16px] py-2.5 text-left text-[10px] font-semibold text-[#5d697b]">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {!loading && users.length === 0 && (
              <tr>
                <td colSpan={6} className="h-[88px] border-t border-[#222a35] text-center text-[#5f6a7c]">
                  조건에 맞는 사용자가 없습니다.
                </td>
              </tr>
            )}
            {users.map((u) => (
              <tr key={u.id} className="hover:bg-[#19212c]">
                <td className="h-[48px] whitespace-nowrap border-t border-[#222a35] px-[16px] text-[#b4bdca]">{u.email}</td>
                <td className="h-[48px] whitespace-nowrap border-t border-[#222a35] px-[16px] text-[#8b96a7]">{u.name ?? '-'}</td>
                <td className="h-[48px] whitespace-nowrap border-t border-[#222a35] px-[16px]">
                  <span
                    className={clsx(
                      'rounded border px-1.5 py-1 text-[10px]',
                      u.role === 'admin' ? 'border-[#2f527d] bg-[#192d45] text-accent-blue' : 'border-[#3d4653] text-[#8f99a8]',
                    )}
                  >
                    {u.role === 'admin' ? '관리자' : '일반 사용자'}
                  </span>
                </td>
                <td className="h-[48px] whitespace-nowrap border-t border-[#222a35] px-[16px] text-[#8b96a7]">{formatDateTime(u.createdAt)}</td>
                <td className="h-[48px] whitespace-nowrap border-t border-[#222a35] px-[16px] text-[#8b96a7]">{u.favoriteCount.toLocaleString()}</td>
                <td className="h-[48px] whitespace-nowrap border-t border-[#222a35] px-[16px] text-[#8b96a7]">{u.activeComplexName ?? '-'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </AdminPanel>
  )
}
