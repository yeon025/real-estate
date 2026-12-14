import { useEffect, useState } from 'react'
import { getAdminProfile, getDatasets } from '../api/adminApi'
import { formatDateTime } from '../format'

export function AdminHeader({ title, description }: { title: string; description: string }) {
  const [lastSync, setLastSync] = useState<string | null>(null)
  const [name, setName] = useState('')

  useEffect(() => {
    getAdminProfile().then((profile) => setName(profile.name))
    getDatasets().then((datasets) => {
      const timestamps = [datasets.sale.lastCollectedAt, datasets.rent.lastCollectedAt, datasets.complex.lastCollectedAt, datasets.official.lastCollectedAt].filter(
        (t): t is string => t != null,
      )
      setLastSync(timestamps.length ? timestamps.sort().at(-1)! : null)
    })
  }, [])

  return (
    <header className="sticky top-0 z-30 flex h-[84px] items-center justify-between border-b border-border-1 bg-surface-0/95 px-[30px] backdrop-blur">
      <div>
        <h1 className="text-[18px] font-semibold text-text-primary">{title}</h1>
        <p className="mt-1 text-[12px] text-[#6e7a8d]">{description}</p>
      </div>
      <div className="flex items-center gap-5">
        <div className="flex items-center gap-2 border-r border-border-1 pr-5">
          <span className="size-1.5 rounded-full bg-[#34d399] shadow-[0_0_0_3px_rgba(52,211,153,0.1)]" />
          <div>
            <small className="block text-[10px] tracking-[0.8px] text-[#596477]">LAST DATA SYNC</small>
            <strong className="mt-0.5 block text-[12px] font-medium text-[#a0aaba]">{formatDateTime(lastSync)}</strong>
          </div>
        </div>
        <div>
          <strong className="block text-[12px] font-medium text-text-primary">{name || '관리자'}</strong>
          <small className="mt-0.5 block text-[10px] text-[#616c7d]">ADMIN</small>
        </div>
      </div>
    </header>
  )
}
