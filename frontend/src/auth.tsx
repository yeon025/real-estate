import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import { getMe } from './api/endpoints'
import { clearToken, getToken, setToken as persistToken } from './api/token'

export interface AuthUser {
  id: number
  name: string
  email: string
  role: 'user' | 'admin'
}

interface AuthContextValue {
  isAuthenticated: boolean
  loading: boolean
  user: AuthUser | null
  login: (token: string) => Promise<void>
  logout: () => void
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    const token = getToken()
    if (!token) {
      setLoading(false)
      return
    }
    getMe()
      .then((me) => setUser({ id: me.id, name: me.name, email: me.email, role: me.role }))
      .catch(() => clearToken())
      .finally(() => setLoading(false))
  }, [])

  const login = async (token: string) => {
    persistToken(token)
    const me = await getMe()
    setUser({ id: me.id, name: me.name, email: me.email, role: me.role })
  }

  const logout = () => {
    clearToken()
    setUser(null)
  }

  return (
    <AuthContext.Provider value={{ isAuthenticated: user !== null, loading, user, login, logout }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}
