import { useNavigate } from 'react-router-dom'
import { Icon } from '../ui/Icon'
import { useApartment } from '../../context/ApartmentContext'
import { useAuth } from '../../auth'

export function LogoutModal() {
  const { logoutModalOpen, closeLogoutModal } = useApartment()
  const { isGuest, logout } = useAuth()
  const navigate = useNavigate()

  if (!logoutModalOpen) return null

  const confirm = () => {
    closeLogoutModal()
    logout()
    navigate('/login')
  }

  return (
    <div
      className="fixed inset-0 z-[100] grid place-items-start justify-items-center bg-[#05070bb8] pt-[11vh] backdrop-blur-[5px]"
      onMouseDown={closeLogoutModal}
    >
      <div
        className="relative w-[min(410px,calc(100vw-30px))] rounded-[9px] border border-[#3a4554] bg-surface-2 p-7 text-center shadow-[0_24px_80px_rgba(0,0,0,0.8)]"
        onMouseDown={(e) => e.stopPropagation()}
      >
        <button
          type="button"
          onClick={closeLogoutModal}
          aria-label="닫기"
          className="absolute right-3.5 top-3.5 text-[#667286]"
        >
          <Icon name="close" />
        </button>
        <div className="mx-auto mb-3.5 grid size-[46px] place-items-center rounded-[9px] border border-[#5e343c] bg-[#2c1c22] text-accent-red">
          <Icon name="logout" size={22} />
        </div>
        <h2 className="text-[15px] font-semibold text-text-primary">
          {isGuest ? '게스트 모드를 종료할까요?' : '로그아웃할까요?'}
        </h2>
        <p className="mt-2 text-[8px] leading-[1.7] text-text-tertiary">
          {isGuest
            ? '이 브라우저에 저장된 관심 아파트는 그대로 남지만, 로그인 화면으로 돌아갑니다.'
            : '현재 애플리케이션 세션을 종료하고 로그인 화면으로 이동합니다.'}
        </p>
        <div className="mt-5 flex justify-center gap-[7px]">
          <button
            type="button"
            onClick={closeLogoutModal}
            className="h-[35px] min-w-[100px] rounded-[5px] border border-[#35404f] text-[9px] text-[#8b96a7]"
          >
            취소
          </button>
          <button
            type="button"
            onClick={confirm}
            className="h-[35px] min-w-[100px] rounded-[5px] border border-[#a23340] bg-[#b73342] text-[9px] text-white"
          >
            {isGuest ? '종료' : '로그아웃'}
          </button>
        </div>
      </div>
    </div>
  )
}
