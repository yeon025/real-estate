import { useEffect, useRef } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { useAuth } from '../auth'

export function AuthCallbackPage() {
  const [params] = useSearchParams()
  const { login } = useAuth()
  const navigate = useNavigate()
  const ran = useRef(false)

  useEffect(() => {
    if (ran.current) return
    ran.current = true

    const token = params.get('token')
    if (!token) {
      navigate('/login?error=missing_token', { replace: true })
      return
    }
    login(token)
      .then(() => navigate('/dashboard', { replace: true }))
      .catch(() => navigate('/login?error=login_failed', { replace: true }))
  }, [params, login, navigate])

  return (
    <div className="flex h-screen items-center justify-center bg-surface-0 text-[13px] text-text-tertiary">
      로그인 처리 중입니다...
    </div>
  )
}
