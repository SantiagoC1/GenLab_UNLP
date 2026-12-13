import { clearSession, session } from './session'

export const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message)
  }
}

/**
 * Pide algo al backend con la sesión puesta. El backend responde los errores con `detalle`; si la
 * sesión ya no vale (401 `invalid_session`) se borra y la app vuelve al ingreso.
 */
export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = session.value?.token
  const response = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...init.headers,
    },
  })
  if (!response.ok) {
    const body = await response.json().catch(() => ({}))
    if (response.status === 401 && body.code === 'invalid_session') clearSession()
    const message = typeof body.detalle === 'string' ? body.detalle : response.statusText
    throw new ApiError(response.status, message)
  }
  return response.json() as Promise<T>
}

/** Texto para mostrar de cualquier error, también cuando el backend no contesta. */
export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message
  return 'No pudimos conectarnos con el servidor. Revisá tu conexión.'
}
