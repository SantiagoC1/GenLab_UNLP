import { useEffect, useState, type ReactNode } from 'react'
import { SESSION_EXPIRED_EVENT } from '../lib/api'
import { clearSession, readSession, saveSession, type Session } from '../lib/session'
import { RolContext } from './rol-context'

export function RolProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(readSession)

  useEffect(() => {
    const onExpired = () => setSession(null)
    window.addEventListener(SESSION_EXPIRED_EVENT, onExpired)
    return () => window.removeEventListener(SESSION_EXPIRED_EVENT, onExpired)
  }, [])

  const startSession = (next: Session) => {
    saveSession(next)
    setSession(next)
  }
  const endSession = () => {
    clearSession()
    setSession(null)
  }

  const rol = session?.rol ?? 'paciente'
  return (
    <RolContext.Provider value={{ rol, session, startSession, endSession }}>
      {children}
    </RolContext.Provider>
  )
}
