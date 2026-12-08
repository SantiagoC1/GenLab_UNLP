import {
  ApiError,
  api,
  errorMessage,
  moduleUnavailableMessage,
  SESSION_EXPIRED_EVENT,
  shouldRetryQuery,
} from './api'
import { clearSession, readSession, saveSession } from './session'
import { mockApi } from '../test-utils'

describe('api', () => {
  beforeEach(() => clearSession())
  afterEach(() => vi.unstubAllGlobals())

  it('sends the session token', async () => {
    saveSession({ token: 'abc', rol: 'paciente', mustChangePassword: false })
    const mock = mockApi({ 'GET /something': { body: {} } })
    await api('/something')
    expect(mock.mock.calls[0][1]?.headers).toMatchObject({ Authorization: 'Bearer abc' })
  })

  it('does not send Authorization without a session', async () => {
    const mock = mockApi({ 'GET /something': { body: {} } })
    await api('/something')
    expect(mock.mock.calls[0][1]?.headers).not.toHaveProperty('Authorization')
  })

  it('ends the session and notifies when the backend says it expired', async () => {
    saveSession({ token: 'abc', rol: 'paciente', mustChangePassword: false })
    mockApi({
      'GET /something': {
        status: 401,
        body: { detalle: 'Sesión inválida o vencida.', code: 'invalid_session' },
      },
    })
    const listener = vi.fn()
    window.addEventListener(SESSION_EXPIRED_EVENT, listener)
    await expect(api('/something')).rejects.toThrow('Sesión inválida o vencida.')
    window.removeEventListener(SESSION_EXPIRED_EVENT, listener)
    expect(readSession()).toBeNull()
    expect(listener).toHaveBeenCalledOnce()
  })

  it('a plain 401 (wrong credentials) does not end the session', async () => {
    saveSession({ token: 'abc', rol: 'paciente', mustChangePassword: false })
    mockApi({ 'GET /something': { status: 401, body: { detalle: 'Credenciales inválidas.' } } })
    await expect(api('/something')).rejects.toThrow('Credenciales inválidas.')
    expect(readSession()).not.toBeNull()
  })

  it('handles the expiry once when several requests are rejected at the same time', async () => {
    saveSession({ token: 'abc', rol: 'paciente', mustChangePassword: false })
    mockApi({
      'GET /a': { status: 401, body: { detalle: 'x', code: 'invalid_session' } },
      'GET /b': { status: 401, body: { detalle: 'x', code: 'invalid_session' } },
      'GET /c': { status: 401, body: { detalle: 'x', code: 'invalid_session' } },
    })
    const listener = vi.fn()
    window.addEventListener(SESSION_EXPIRED_EVENT, listener)
    await Promise.allSettled([api('/a'), api('/b'), api('/c')])
    window.removeEventListener(SESSION_EXPIRED_EVENT, listener)
    expect(listener).toHaveBeenCalledOnce()
  })

  it('a 403 keeps the session and shows the permission message', async () => {
    saveSession({ token: 'abc', rol: 'paciente', mustChangePassword: false })
    mockApi({ 'GET /something': { status: 403, body: { detalle: 'No tenés permiso.' } } })
    const listener = vi.fn()
    window.addEventListener(SESSION_EXPIRED_EVENT, listener)
    await expect(api('/something')).rejects.toThrow('No tenés permiso.')
    window.removeEventListener(SESSION_EXPIRED_EVENT, listener)
    expect(readSession()).not.toBeNull()
    expect(listener).not.toHaveBeenCalled()
  })

  describe('no role override', () => {
    afterEach(() => localStorage.clear())

    it.each([true, false])('never sends X-Dev-* headers (session: %s)', async (withSession) => {
      localStorage.setItem('genlab.rol-dev', 'gerente_medico')
      localStorage.setItem('genlab.user-dev', 'otro@example.com')
      if (withSession) saveSession({ token: 'abc', rol: 'paciente', mustChangePassword: false })
      const mock = mockApi({ 'GET /something': { body: {} } })
      await api('/something')
      const headers = mock.mock.calls[0][1]?.headers
      expect(headers).not.toHaveProperty('X-Dev-Role')
      expect(headers).not.toHaveProperty('X-Dev-User')
    })
  })
})

/** Every key `InvalidIntegration` is raised with in the backend (any case). */
const BACKEND_KEYS = [
  'obras_sociales',
  'cupones',
  'mercadopago',
  'familiograma',
  'SNOMED',
  'CDSS',
  'Apigen',
  'mail',
  'avisos',
  'chatbot',
]
const SUFFIX =
  'no está disponible en este momento. Probá de nuevo en unos minutos; no se cambió nada.'

describe('errorMessage', () => {
  const unavailable = (key: string) =>
    new ApiError(503, `El módulo externo '${key}' no está disponible.`)

  it.each(BACKEND_KEYS)('names a friendly module for the key %s and never the key', (key) => {
    const text = errorMessage(unavailable(key))
    expect(text.endsWith(SUFFIX)).toBe(true)
    expect(text).not.toMatch(/^Un servicio externo/)
    expect(text.toLowerCase()).not.toContain(`'${key.toLowerCase()}'`)
    expect(text).not.toContain('_')
  })

  it('names the "email" key like "mail"', () => {
    expect(errorMessage(unavailable('email'))).toBe(errorMessage(unavailable('mail')))
    expect(errorMessage(unavailable('email'))).toBe(`El servicio de correo ${SUFFIX}`)
  })

  it('uses distinct names, so the user knows which module failed', () => {
    const names = BACKEND_KEYS.map((key) => errorMessage(unavailable(key)))
    expect(new Set(names).size).toBe(BACKEND_KEYS.length)
  })

  it('falls back to a generic message for an unknown key, without leaking it', () => {
    const text = errorMessage(unavailable('modulo_secreto_interno'))
    expect(text).toBe(`Un servicio externo ${SUFFIX}`)
    expect(text).not.toContain('modulo_secreto_interno')
  })

  it('keeps the message of a 503 that names no module, and is generic when it has none', () => {
    expect(errorMessage(new ApiError(503, 'El servicio no responde.'))).toBe(
      'El servicio no responde.',
    )
    expect(errorMessage(new ApiError(503, ''))).toBe(`Un servicio externo ${SUFFIX}`)
    expect(moduleUnavailableMessage(null)).toBe(`Un servicio externo ${SUFFIX}`)
  })

  it('keeps the message the backend sent for any other status', () => {
    expect(errorMessage(new ApiError(409, 'Ya elegiste una cobertura.'))).toBe(
      'Ya elegiste una cobertura.',
    )
    expect(errorMessage(new ApiError(500, 'Error interno.'))).toBe('Error interno.')
  })

  it('says there is no connection when the request did not get an answer', () => {
    expect(errorMessage(new TypeError('Failed to fetch'))).toBe(
      'No pudimos conectarnos. Revisá tu conexión.',
    )
  })
})

describe('shouldRetryQuery', () => {
  it('does not retry a 4xx or a 503', () => {
    expect(shouldRetryQuery(0, new ApiError(404, 'x'))).toBe(false)
    expect(shouldRetryQuery(0, new ApiError(422, 'x'))).toBe(false)
    expect(shouldRetryQuery(0, new ApiError(503, 'x'))).toBe(false)
  })

  it('retries a 500 or a network failure once', () => {
    expect(shouldRetryQuery(0, new ApiError(500, 'x'))).toBe(true)
    expect(shouldRetryQuery(0, new TypeError('Failed to fetch'))).toBe(true)
    expect(shouldRetryQuery(1, new ApiError(500, 'x'))).toBe(false)
  })
})
