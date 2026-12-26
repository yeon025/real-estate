import { AdminIcon } from './AdminIcon'
import { AdminModalBackdrop } from './AdminModal'
import type { CleanupPreview } from '../api/adminApi'

export function CleanupConfirmModal({
  close,
  confirm,
  preview,
  confirming,
  districtLabel,
}: {
  close: () => void
  confirm: () => void
  preview: CleanupPreview
  confirming: boolean
  districtLabel: string
}) {
  const transactionCount = preview.saleCount + preview.rentCount

  return (
    <AdminModalBackdrop close={close}>
      <div
        className="relative w-[min(460px,calc(100vw-30px))] rounded-[9px] border border-[#5a3540] bg-surface-2 p-[30px] text-center shadow-[0_24px_80px_rgba(0,0,0,0.8)]"
        onMouseDown={(e) => e.stopPropagation()}
      >
        <button type="button" onClick={close} className="absolute right-3.5 top-3.5 text-[#667286]" aria-label="닫기">
          <AdminIcon name="close" />
        </button>
        <span className="mx-auto mb-[18px] grid size-12 place-items-center rounded-[9px] border border-[#63313a] bg-[#321b22] text-accent-red">
          <AdminIcon name="trash" size={26} />
        </span>
        <h3 className="text-[18px] font-semibold text-text-primary">{districtLabel}의 매칭 안 된 데이터를 삭제할까요?</h3>
        <p className="mt-2 text-[11px] leading-[1.7] text-[#788497]">
          단지에 연결되지 않은 건물 {preview.apartmentCount.toLocaleString()}개와 그 거래 {transactionCount.toLocaleString()}건
          (매매 {preview.saleCount.toLocaleString()} · 전월세 {preview.rentCount.toLocaleString()})을 지웁니다.
          <br />
          <strong className="text-accent-red">삭제하면 되돌릴 수 없습니다.</strong> 복구하려면 해당 지역·월을 외부 API로 다시 수집해야 합니다.
        </p>
        <div className="mt-[21px] flex justify-end gap-1.5">
          <button type="button" onClick={close} className="h-[38px] min-w-[94px] rounded-md border border-[#35404f] px-3.5 text-[11px] text-[#8b96a7]">
            취소
          </button>
          <button
            type="button"
            onClick={confirm}
            disabled={confirming}
            className="flex h-[38px] min-w-[94px] items-center justify-center gap-1.5 rounded-md bg-[#b8333f] px-3.5 text-[11px] text-white hover:bg-[#c84450] disabled:opacity-55"
          >
            {confirming ? '삭제 중...' : '삭제 실행'}
          </button>
        </div>
      </div>
    </AdminModalBackdrop>
  )
}
