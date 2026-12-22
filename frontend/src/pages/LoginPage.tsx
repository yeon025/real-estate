import { useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { useAuth } from '../auth'
import { getGoogleLoginUrl } from '../api/endpoints'
import googleMark from '../assets/icons/google-mark.svg'

export function LoginPage() {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const { enterGuestMode } = useAuth()
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(
    params.get('error') ? '로그인에 실패했습니다. 다시 시도해주세요.' : null,
  )

  const handleLogin = async () => {
    setLoading(true)
    setError(null)
    try {
      const { authorizationUrl } = await getGoogleLoginUrl()
      window.location.href = authorizationUrl
    } catch {
      setError('로그인을 시작할 수 없습니다. 잠시 후 다시 시도해주세요.')
      setLoading(false)
    }
  }

  const handleGuest = () => {
    enterGuestMode()
    navigate('/dashboard')
  }

  return (
    <div
      className="flex h-screen items-center justify-center px-4"
      style={{
        background: 'radial-gradient(circle at 50% 28%, #17263a 0, transparent 32%), #0b0e14',
      }}
    >
      <div className="w-full max-w-[440px] rounded-xl border border-[#344050] bg-surface-2 p-7 shadow-[0_24px_70px_rgba(0,0,0,0.56)]">
        <div className="flex flex-col items-center pb-3">
          <div className="flex size-8 items-center justify-center rounded-md bg-[#2d71d5] text-base font-bold text-white">A</div>
          <p className="pt-3 text-[10px] font-bold tracking-[1.5px] text-[#6f9dd3]">APT ANALYTICS</p>
        </div>
        <h1 className="pt-2 text-center text-[21px] font-semibold leading-[1.4] text-text-primary">
          아파트 가격 데이터를
          <br />
          한눈에 분석하세요
        </h1>
        <button
          type="button"
          onClick={handleLogin}
          disabled={loading}
          className="mt-5 flex h-[43px] w-full items-center justify-center gap-2.5 rounded-md border border-[#d9dde4] bg-[#f8fafc] text-[12px] font-semibold text-[#20242a] disabled:opacity-60"
        >
          <img src={googleMark} alt="" className="size-[18px]" />
          {loading ? '이동 중...' : 'Google 계정으로 계속하기'}
        </button>
        {error && <p className="pt-3 text-center text-[11px] text-accent-red">{error}</p>}
        <button
          type="button"
          onClick={handleGuest}
          className="mt-2.5 flex h-[43px] w-full items-center justify-center rounded-md border border-dashed border-[#3b4554] text-[12px] font-medium text-text-secondary hover:border-[#5486bf] hover:text-[#89b9f3]"
        >
          게스트로 둘러보기
        </button>
        <p className="pt-4 text-center text-[9px] leading-[1.6] text-[#566275]">
          Google 로그인 시 서비스 이용약관과 개인정보 처리방침에 동의하게 됩니다.
          <br />
          게스트는 관심 아파트가 이 브라우저에만 저장되고, AI 분석 횟수에 제한이 있습니다.
        </p>
      </div>
    </div>
  )
}
