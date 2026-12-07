import { useQueryClient } from '@tanstack/react-query'
import { Fragment, useEffect, useState, type ReactNode } from 'react'
import { SESSION_EXPIRED_EVENT } from '../lib/api'
import {
  clearSession,
  readSession,
  saveSession,
  type Session,
} from '../lib/session'
import { RolContext } from './rol-context'

export function RolProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()

  const [session, setSession] = useState<Session | null>(readSession)
  const [identityVersion, setIdentityVersion] = useState(0)

  useEffect(() => {
    const onExpired = () => {
      queryClient.clear()
      setSession(null)
      setIdentityVersion((version) => version + 1)
    }

    window.addEventListener(SESSION_EXPIRED_EVENT, onExpired)

    return () => {
      window.removeEventListener(SESSION_EXPIRED_EVENT, onExpired)
    }
  }, [queryClient])

  const startSession = (nextSession: Session) => {
    queryClient.clear()

    saveSession(nextSession)
    setSession(nextSession)
    setIdentityVersion((version) => version + 1)
  }

  const endSession = () => {
    queryClient.clear()

    clearSession()
    setSession(null)
    setIdentityVersion((version) => version + 1)
  }

  const rol = session?.rol ?? 'paciente'

  return (
    <RolContext.Provider value={{ rol, session, startSession, endSession }}>
      <Fragment key={identityVersion}>{children}</Fragment>
    </RolContext.Provider>
  )
}