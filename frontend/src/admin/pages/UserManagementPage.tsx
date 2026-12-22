import { useEffect, useState } from 'react'
import { AdminShell } from '../components/AdminShell'
import { StatusCard } from '../components/StatusCard'
import { UserTable } from '../components/UserTable'
import { GuestActivityPanel } from '../components/GuestActivityPanel'
import { getGuestsSummary, getUsersSummary, type GuestsSummary, type UsersSummary } from '../api/adminApi'

export function UserManagementPage() {
  const [summary, setSummary] = useState<UsersSummary | null>(null)
  const [guests, setGuests] = useState<GuestsSummary | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    Promise.all([getUsersSummary(), getGuestsSummary()])
      .then(([u, g]) => {
        setSummary(u)
        setGuests(g)
      })
      .finally(() => setLoading(false))
  }, [])

  if (loading || !summary || !guests) {
    return (
      <AdminShell title="사용자 관리" description="가입한 사용자와 게스트(비로그인) 이용 현황을 확인합니다.">
        <p className="py-10 text-center text-[13px] text-text-tertiary">불러오는 중...</p>
      </AdminShell>
    )
  }

  return (
    <AdminShell title="사용자 관리" description="가입한 사용자와 게스트(비로그인) 이용 현황을 확인합니다.">
      <div className="mb-2.5 grid grid-cols-1 gap-2.5 sm:grid-cols-2 xl:grid-cols-3">
        <StatusCard
          icon="user"
          color="#60A5FA"
          label="전체 사용자"
          value={`${summary.totalUsers.toLocaleString()}명`}
          primaryLabel="관리자"
          primary={`${summary.adminUsers.toLocaleString()}명`}
          secondaryLabel="일반 사용자"
          secondary={`${(summary.totalUsers - summary.adminUsers).toLocaleString()}명`}
        />
        <StatusCard
          icon="user"
          color="#A78BFA"
          label="신규 가입 (7일)"
          value={`${summary.newUsers7d.toLocaleString()}명`}
          primaryLabel="전체 대비"
          primary={summary.totalUsers > 0 ? `${((summary.newUsers7d / summary.totalUsers) * 100).toFixed(1)}%` : '-'}
          secondaryLabel="전체 사용자"
          secondary={`${summary.totalUsers.toLocaleString()}명`}
        />
        <StatusCard
          icon="user"
          color="#34D399"
          label="오늘 게스트 호출"
          value={`${summary.guestCallsToday.toLocaleString()}건`}
          primaryLabel="최근 2일 활동 IP"
          primary={`${summary.guestActiveRecent.toLocaleString()}개`}
          secondaryLabel="식별 방식"
          secondary="IP 해시"
        />
      </div>
      <div className="mb-2.5 grid grid-cols-1 gap-2.5 xl:grid-cols-[minmax(0,1.6fr)_minmax(280px,1fr)]">
        <UserTable />
        <GuestActivityPanel data={guests} />
      </div>
    </AdminShell>
  )
}
