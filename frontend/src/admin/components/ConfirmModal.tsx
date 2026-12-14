import { AdminIcon } from './AdminIcon'
import { AdminModalBackdrop } from './AdminModal'

export function ConfirmModal({
  close,
  apply,
  previewCount,
  applying,
}: {
  close: () => void
  apply: () => void
  previewCount: number
  applying: boolean
}) {
  return (
    <AdminModalBackdrop close={close}>
      <div
        className="relative w-[min(460px,calc(100vw-30px))] rounded-[9px] border border-[#3a4554] bg-surface-2 p-[30px] text-center shadow-[0_24px_80px_rgba(0,0,0,0.8)]"
        onMouseDown={(e) => e.stopPropagation()}
      >
        <button type="button" onClick={close} className="absolute right-3.5 top-3.5 text-[#667286]" aria-label="닫기">
          <AdminIcon name="close" />
        </button>
        <span className="mx-auto mb-[18px] grid size-12 place-items-center rounded-[9px] border border-[#315a82] bg-[#192d45] text-accent-blue">
          <AdminIcon name="database" size={26} />
        </span>
        <h3 className="text-[18px] font-semibold text-text-primary">데이터베이스에 반영할까요?</h3>
        <p className="mt-2 text-[11px] leading-[1.7] text-[#788497]">
          검증을 통과한 {previewCount.toLocaleString()}건의 API 응답을 PostgreSQL에 저장합니다.
          <br />
          이미 저장된 데이터는 최신 값으로 갱신됩니다.
        </p>
        <div className="mt-[21px] flex justify-end gap-1.5">
          <button type="button" onClick={close} className="h-[38px] min-w-[94px] rounded-md border border-[#35404f] px-3.5 text-[11px] text-[#8b96a7]">
            취소
          </button>
          <button
            type="button"
            onClick={apply}
            disabled={applying}
            className="flex h-[38px] min-w-[94px] items-center justify-center gap-1.5 rounded-md bg-[#2867ad] px-3.5 text-[11px] text-white hover:bg-[#3378c4] disabled:opacity-55"
          >
            {applying ? '반영 중...' : 'DB 반영 실행'}
          </button>
        </div>
      </div>
    </AdminModalBackdrop>
  )
}
