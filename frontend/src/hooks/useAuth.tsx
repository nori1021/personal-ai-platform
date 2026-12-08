import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { api, getStoredKey, storeKey } from '../services/api'
import type { WhoAmI } from '../types/api'

interface AuthState {
  principal: WhoAmI | null
  checking: boolean
  login: (key: string) => Promise<void>
  logout: () => void
  can: (scope: string) => boolean
}

const AuthContext = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [principal, setPrincipal] = useState<WhoAmI | null>(null)
  const [checking, setChecking] = useState(() => getStoredKey() !== null)

  const logout = useCallback(() => {
    storeKey(null)
    setPrincipal(null)
  }, [])

  const login = useCallback(async (key: string) => {
    const me = await api<WhoAmI>('/auth/me', { key })
    storeKey(key)
    setPrincipal(me)
  }, [])

  useEffect(() => {
    const key = getStoredKey()
    if (!key) return
    api<WhoAmI>('/auth/me', { key })
      .then(setPrincipal)
      .catch(() => setPrincipal(null))
      .finally(() => setChecking(false))
  }, [])

  useEffect(() => {
    const onUnauthorized = () => logout()
    window.addEventListener('pap:unauthorized', onUnauthorized)
    return () => window.removeEventListener('pap:unauthorized', onUnauthorized)
  }, [logout])

  const value = useMemo<AuthState>(
    () => ({
      principal,
      checking,
      login,
      logout,
      can: (scope) => !!principal && (principal.scopes.includes('admin') || principal.scopes.includes(scope)),
    }),
    [principal, checking, login, logout],
  )
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

// eslint-disable-next-line react/only-export-components
export function useAuth(): AuthState {
  const context = useContext(AuthContext)
  if (!context) throw new Error('useAuth must be used inside AuthProvider')
  return context
}
