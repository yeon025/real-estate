import { useNavigate } from 'react-router-dom'

const MESSAGES: Record<string, string> = {
  LLM_NOT_CONFIGURED: 'AI 분석 기능이 아직 설정되지 않았습니다. 관리자에게 문의해주세요.',
  LLM_ERROR: 'AI 서비스 응답에 실패했습니다. 잠시 후 다시 시도해주세요.',
  ANALYSIS_DATA_UNAVAILABLE: '분석에 필요한 데이터를 조회하지 못했습니다. 잠시 후 다시 시도해주세요.',
  ANALYSIS_TIMEOUT: '분석 시간이 초과되었습니다. 질문을 더 구체적으로 좁혀서 다시 시도해주세요.',
  COMPLEX_NOT_FOUND: '선택한 단지를 찾을 수 없습니다.',
}

export function errorMessage(code: string, fallback: string) {
  return MESSAGES[code] ?? fallback
}

export function ErrorBanner({ message, code }: { message: string; code?: string }) {
  const navigate = useNavigate()
  const isGuestLimited = code === 'GUEST_RATE_LIMITED'

  return (
    <div role="alert" className="rounded-lg border border-[#6b2a33] bg-[#3a1920] px-4 py-3 text-[12px] text-accent-red">
      <p>{message}</p>
      {isGuestLimited && (
        <button
          type="button"
          onClick={() => navigate('/login')}
          className="mt-2 rounded-md border border-[#a23340] px-3 py-1.5 text-[11px] text-white hover:bg-[#4a2128]"
        >
          로그인하기
        </button>
      )}
    </div>
  )
}
