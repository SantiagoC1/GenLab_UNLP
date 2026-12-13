import { createContext, useContext } from 'react'
import type { Session } from '../lib/session'
import type { Rol } from './roles'

interface RolContextValue {
  /**
   * Role of the authenticated user, from the session and nowhere else. The protected screens only
   * render with a session; without one it is the least privileged role and nothing uses it.
   */
  rol: Rol
  session: Session | null
  startSession: (session: Session) => void
  endSession: () => void
}

export const RolContext = createContext<RolContextValue | null>(null)

export function useRol(): RolContextValue {
  const ctx = useContext(RolContext)
  if (!ctx) throw new Error('useRol debe usarse dentro de RolProvider')
  return ctx
}
