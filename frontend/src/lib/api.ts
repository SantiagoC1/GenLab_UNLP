import { clearSession, readSession } from './session'

/** Base URL of the backend. The single place that defines the default; import it, do not repeat it. */
export const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

export const SESSION_EXPIRED_EVENT = 'genlab:session-expired'

export interface FieldError {
  field: string
  message: string
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    public code?: string,
    public errors: FieldError[] = [],
    /** Seconds from the Retry-After header (429 and 503), when the server sent one. */
    public retryAfter?: number,
  ) {
    super(message)
  }
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const session = readSession()
  const response = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(session ? { Authorization: `Bearer ${session.token}` } : {}),
      ...init?.headers,
    },
  })
  if (!response.ok) {
    const body = await response.json().catch(() => ({}))
    if (response.status === 401 && body.code === 'invalid_session') {
      clearSession()
      window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT))
    }
    // `detalle` es el formato de error de todo el backend (core/errors.py)
    const message = body.detalle ?? body.detail ?? response.statusText
    const retryAfter = Number(response.headers.get('Retry-After'))
    throw new ApiError(
      response.status,
      message,
      body.code,
      body.errors,
      Number.isFinite(retryAfter) && retryAfter > 0 ? retryAfter : undefined,
    )
  }
  return response.json() as Promise<T>
}

/** Cuerpo JSON para api(): api('/ruta', { method: 'POST', ...json({ a: 1 }) }) */
export function json(body: unknown): { body: string } {
  return { body: JSON.stringify(body) }
}

/**
 * What the backend names in a 503 (`InvalidIntegration`): "El módulo externo '<key>' no está
 * disponible." The keys are internal; the user sees these names instead. Keys are lowercase here
 * and matched without regard to case, because the backend writes some of them as "Apigen" or "CDSS".
 */
const MODULOS_EXTERNOS: Record<string, string> = {
  obras_sociales: 'El módulo de obras sociales',
  cupones: 'El módulo de cupones',
  mercadopago: 'Mercado Pago',
  familiograma: 'El módulo de familiograma',
  snomed: 'El servicio de términos clínicos (SNOMED)',
  cdss: 'El sistema de apoyo a la decisión clínica',
  apigen: 'El módulo de genes (Apigen)',
  mail: 'El servicio de correo',
  email: 'El servicio de correo',
  avisos: 'El servicio de avisos',
  chatbot: 'El chatbot',
}

const MODULO_NO_IDENTIFICADO = 'Un servicio externo'
const ERROR_DE_CONEXION = 'No pudimos conectarnos. Revisá tu conexión.'

/** The key of the module named in the backend message, or null when it names none. */
function moduloDelMensaje(message: string): string | null {
  return /^El módulo externo '([^']+)'/.exec(message)?.[1] ?? null
}

/** The user-facing text of a module that does not answer. It never shows the internal key. */
export function moduleUnavailableMessage(key: string | null): string {
  const nombre = (key && MODULOS_EXTERNOS[key.toLowerCase()]) || MODULO_NO_IDENTIFICADO
  return `${nombre} no está disponible en este momento. Probá de nuevo en unos minutos; no se cambió nada.`
}

/**
 * The message to show the user for any failed request, and the only place that decides it: a
 * module that is down (503, raised with an internal key) is told in plain words, other errors keep
 * what the backend said, and
 * no answer at all is a connection problem. Use it instead of `error.message`.
 */
export function errorMessage(error: unknown): string {
  if (!(error instanceof ApiError)) return ERROR_DE_CONEXION
  if (error.status === 503) {
    const key = moduloDelMensaje(error.message)
    // A 503 that does not name a module already carries a message written for the user.
    if (key === null && error.message.trim() !== '') return error.message
    return moduleUnavailableMessage(key)
  }
  return error.message
}

/**
 * The failures worth asking again: not 4xx (the same request fails the same way) and not 503 (the
 * module is down, and asking three more times only delays the message). Anything else is tried
 * once more.
 */
export function shouldRetryQuery(failureCount: number, error: unknown): boolean {
  if (
    error instanceof ApiError &&
    (error.status === 503 || (error.status >= 400 && error.status < 500))
  ) {
    return false
  }
  return failureCount < 1
}
