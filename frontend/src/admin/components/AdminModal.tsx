import type { ReactNode } from 'react'
import { createPortal } from 'react-dom'

// body에 포탈로 그린다 - 메인 콘텐츠 영역에 CSS transform(확대)이 걸려 있으면, 그 안에서
// position:fixed인 배경이 뷰포트가 아니라 그 transform 조상 기준으로 다시 잡혀버리기 때문.
export function AdminModalBackdrop({ close, children }: { close: () => void; children: ReactNode }) {
  return createPortal(
    <div
      className="fixed inset-0 z-[100] grid place-items-center bg-[#05070bc7] p-5 backdrop-blur-[5px]"
      onMouseDown={close}
    >
      {children}
    </div>,
    document.body,
  )
}
