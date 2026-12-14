import type { ReactNode } from 'react'

export function AdminModalBackdrop({ close, children }: { close: () => void; children: ReactNode }) {
  return (
    <div
      className="fixed inset-0 z-[100] grid place-items-center bg-[#05070bc7] p-5 backdrop-blur-[5px]"
      onMouseDown={close}
    >
      {children}
    </div>
  )
}
