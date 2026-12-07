import { useQueryClient } from '@tanstack/react-query'
import { Fragment, useEffect, useState, type ReactNode } from 'react'
import { SESSION_EXPIRED_EVENT } from '../lib/api'
import {
  DEV_ROLE_KEY,
  DEV_USER_KEY,
  clearSession,
  readSession,
  saveSession,
  type Session,
} from '../lib/session'
import { RolContext } from './rol-context'
import { ROLES, type Rol } from './roles'

function getInitialRole(): Rol {
  const savedRole = localStorage.getItem(DEV_ROLE_KEY)

  return ROLES.find((role) => role === savedRole) ?? 'paciente'
}

export function RolProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()

  const [devRole, setDevRole] = useState<Rol>(getInitialRole)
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

  useEffect(() => {
    const onStorageChange = (event: StorageEvent) => {
      if (event.storageArea !== localStorage) return

      if (event.key !== DEV_ROLE_KEY && event.key !== DEV_USER_KEY && event.key !== null) {
        return
      }

      setDevRole(getInitialRole())

      if (!readSession()) {
        queryClient.clear()
        setIdentityVersion((version) => version + 1)
      }
    }

    window.addEventListener('storage', onStorageChange)

    return () => {
      window.removeEventListener('storage', onStorageChange)
    }
  }, [queryClient])

  const setRol = (nextRole: Rol) => {
    if (nextRole === devRole) return

    if (!session) {
      queryClient.clear()
      setIdentityVersion((version) => version + 1)
    }

    localStorage.setItem(DEV_ROLE_KEY, nextRole)
    setDevRole(nextRole)
  }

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

  const rol = session?.rol ?? devRole

  return (
    <RolContext.Provider value={{ rol, setRol, session, startSession, endSession }}>
      <Fragment key={identityVersion}>{children}</Fragment>
    </RolContext.Provider>
  )
}
