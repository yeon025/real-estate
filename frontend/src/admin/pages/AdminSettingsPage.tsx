import { useEffect, useState } from 'react'
import { AdminShell } from '../components/AdminShell'
import { AdminPanel, AdminPanelHead } from '../components/AdminPanel'
import { getAdminProfile, type AdminProfile } from '../api/adminApi'
import { formatDateTime } from '../format'

export function AdminSettingsPage() {
  const [profile, setProfile] = useState<AdminProfile | null>(null)

  useEffect(() => {
    getAdminProfile().then(setProfile)
  }, [])

  return (
    <AdminShell title="관리자 설정" description="관리자 프로필을 관리합니다.">
      <div className="grid grid-cols-1 gap-2.5 lg:max-w-[420px]">
        <AdminPanel>
          <AdminPanelHead eyebrow="ADMIN PROFILE" title="관리자 프로필" />
          {profile && (
            <>
              <div className="flex items-center gap-3 border-b border-border-1 p-[21px]">
                <div>
                  <span className="block text-[10px] font-bold tracking-wide text-[#5f8fc7]">{profile.role === 'admin' ? 'ADMIN' : 'USER'}</span>
                  <strong className="mt-1 block text-[15px] text-text-primary">{profile.name}</strong>
                  <small className="mt-1 block text-[11px] text-[#697588]">{profile.email}</small>
                </div>
              </div>
              <dl className="px-4 pb-3 pt-1.5">
                <div className="flex justify-between border-b border-[#252d38] py-2.5 text-[11px] text-[#707c8f]">
                  <dt>역할</dt>
                  <dd className="text-[#a4aebb]">{profile.role === 'admin' ? '관리자' : '일반 사용자'}</dd>
                </div>
                <div className="flex justify-between py-2.5 text-[11px] text-[#707c8f]">
                  <dt>가입일</dt>
                  <dd className="text-[#a4aebb]">{formatDateTime(profile.createdAt)}</dd>
                </div>
              </dl>
            </>
          )}
        </AdminPanel>
      </div>
    </AdminShell>
  )
}
