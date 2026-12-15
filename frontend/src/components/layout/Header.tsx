import bellIcon from '../../assets/icons/bell.svg'
import { useApartment } from '../../context/ApartmentContext'
import { useAuth } from '../../auth'
import { HeaderShell } from './HeaderShell'

export function Header() {
  const { selected } = useApartment()
  const { user } = useAuth()

  return (
    <HeaderShell
      className="px-6"
      left={
        <div className="flex flex-col">
          <span className="text-[11px] text-text-tertiary">현재 분석 단지</span>
          <span className="text-[14px] font-bold text-text-primary">{selected ? selected.name : '관심 단지 없음'}</span>
        </div>
      }
      right={
        <>
          <button type="button" aria-label="알림">
            <img src={bellIcon} alt="" className="size-[18px]" />
          </button>

          <span className="text-[12px] font-bold text-text-primary">{user?.name ?? ''}</span>
        </>
      }
    />
  )
}
