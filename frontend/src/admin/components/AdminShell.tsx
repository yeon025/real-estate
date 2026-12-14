import type { ReactNode } from 'react'
import { AdminSidebar } from './AdminSidebar'
import { AdminHeader } from './AdminHeader'

export function AdminShell({
  title,
  description,
  children,
}: {
  title: string
  description: string
  children: ReactNode
}) {
  return (
    <div className="min-h-screen bg-surface-0 text-[15px] text-text-primary">
      <AdminSidebar />
      <div className="ml-[266px] min-w-0">
        <AdminHeader title={title} description={description} />
        <main className="mx-auto max-w-[1764px] px-[30px] pb-[47px] pt-5">{children}</main>
      </div>
    </div>
  )
}
