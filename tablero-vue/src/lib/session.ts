import { ref } from 'vue'

export interface Session {
  token: string
  role: string
  email: string
}

export const ALLOWED_ROLES = ['gerente_medico', 'administrador_general']

const SESSION_KEY = 'genlab.bi.session'
const DEVICE_KEY = 'genlab.bi.device'

/** Lee la sesión de la pestaña; si el rol no puede ver el tablero, no hay sesión. */
function readSession(): Session | null {
  const raw = sessionStorage.getItem(SESSION_KEY)
  if (!raw) return null
  const stored = JSON.parse(raw) as Session
  return ALLOWED_ROLES.includes(stored.role) ? stored : null
}

/** La sesión actual. Es reactiva: al borrarla la app vuelve sola a la pantalla de ingreso. */
export const session = ref<Session | null>(readSession())

export function saveSession(value: Session): void {
  sessionStorage.setItem(SESSION_KEY, JSON.stringify(value))
  session.value = value
}

export function clearSession(): void {
  sessionStorage.removeItem(SESSION_KEY)
  session.value = null
}

/**
 * Identificador de este navegador. El backend lo usa para decidir si pide el código por mail:
 * un dispositivo nuevo lo necesita una vez. Queda en localStorage para que sobreviva a la pestaña.
 */
export function getDeviceId(): string {
  let id = localStorage.getItem(DEVICE_KEY)
  if (!id) {
    id = crypto.randomUUID()
    localStorage.setItem(DEVICE_KEY, id)
  }
  return id
}
