import { useEffect, useState } from 'react'
import clsx from 'clsx'
import { AdminShell } from '../components/AdminShell'
import { AdminPanel, AdminPanelHead } from '../components/AdminPanel'
import { getAdminProfile, getNotificationSettings, updateNotificationSettings, type AdminProfile, type NotificationSettings } from '../api/adminApi'
import { formatDateTime } from '../format'

const NOTIFICATIONS = [
  { id: 'failure' as const, label: '수집 실패 알림', desc: 'API 호출 또는 DB 반영 실패 시 즉시 알림' },
  { id: 'complete' as const, label: '수집 완료 알림', desc: '수동 수집 작업 완료 시 결과 알림' },
  { id: 'weekly' as const, label: '주간 운영 리포트', desc: '매주 월요일 데이터 현황 요약 발송' },
]

export function AdminSettingsPage() {
  const [profile, setProfile] = useState<AdminProfile | null>(null)
  const [alerts, setAlerts] = useState<NotificationSettings | null>(null)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    getAdminProfile().then(setProfile)
    getNotificationSettings().then(setAlerts)
  }, [])

  const toggle = async (id: keyof NotificationSettings) => {
    if (!alerts || saving) return
    const next = { ...alerts, [id]: !alerts[id] }
    setAlerts(next)
    setSaving(true)
    try {
      await updateNotificationSettings(next)
    } finally {
      setSaving(false)
    }
  }

  return (
    <AdminShell title="관리자 설정" description="관리자 프로필과 알림 정책을 관리합니다.">
      <div className="grid grid-cols-1 gap-2.5 lg:grid-cols-[minmax(260px,0.75fr)_minmax(360px,1.25fr)]">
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

        <AdminPanel>
          <AdminPanelHead eyebrow="NOTIFICATIONS" title="운영 알림 설정" />
          {alerts &&
            NOTIFICATIONS.map((item) => (
              <div key={item.id} className="flex items-center justify-between border-b border-border-1 px-[20px] py-[18px] last:border-0">
                <p>
                  <strong className="block text-[12px] font-medium text-text-primary">{item.label}</strong>
                  <span className="mt-1 block text-[10px] text-[#687487]">{item.desc}</span>
                </p>
                <button
                  type="button"
                  onClick={() => toggle(item.id)}
                  disabled={saving}
                  className={clsx('relative h-[17px] w-[31px] rounded-full disabled:opacity-60', alerts[item.id] ? 'bg-[#285f90]' : 'bg-[#303947]')}
                >
                  <i
                    className={clsx(
                      'absolute left-0 top-[3px] size-[11px] rounded-full transition-transform',
                      alerts[item.id] ? 'translate-x-[17px] bg-[#8ec5ff]' : 'translate-x-[3px] bg-[#7b8798]',
                    )}
                  />
                </button>
              </div>
            ))}
        </AdminPanel>
      </div>
    </AdminShell>
  )
}
