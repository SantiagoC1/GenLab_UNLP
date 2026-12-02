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

  describe('DEV auth bypass', () => {
    beforeEach(() => vi.stubEnv('VITE_DEV_AUTH', undefined))
    afterEach(() => {
      localStorage.clear()
      vi.unstubAllEnvs()
    })

    it('sends the role chosen in the DEV selector when there is no session', async () => {
      localStorage.setItem('genlab.rol-dev', 'gerente_medico')
      const mock = mockApi({ 'GET /something': { body: {} } })
      await api('/something')
      expect(mock.mock.calls[0][1]?.headers).toMatchObject({ 'X-Dev-Role': 'gerente_medico' })
      expect(mock.mock.calls[0][1]?.headers).not.toHaveProperty('X-Dev-User')
    })

    it('uses the same default role as the selector and ignores an unknown one', async () => {
      localStorage.setItem('genlab.rol-dev', 'superusuario')
      const mock = mockApi({ 'GET /something': { body: {} } })
      await api('/something')
      expect(mock.mock.calls[0][1]?.headers).toMatchObject({ 'X-Dev-Role': 'paciente' })
    })

    it('also sends X-Dev-User when one was chosen', async () => {
      localStorage.setItem('genlab.rol-dev', 'paciente')
      localStorage.setItem('genlab.user-dev', 'martin.gomez@example.com')
      const mock = mockApi({ 'GET /something': { body: {} } })
      await api('/something')
      expect(mock.mock.calls[0][1]?.headers).toMatchObject({
        'X-Dev-Role': 'paciente',
        'X-Dev-User': 'martin.gomez@example.com',
      })
    })

    it('sends nothing when there is a real session', async () => {
      localStorage.setItem('genlab.rol-dev', 'gerente_medico')
      saveSession({ token: 'abc', rol: 'paciente', mustChangePassword: false })
      const mock = mockApi({ 'GET /something': { body: {} } })
      await api('/something')
      expect(mock.mock.calls[0][1]?.headers).not.toHaveProperty('X-Dev-Role')
    })

    it('sends nothing when VITE_DEV_AUTH is false', async () => {
      vi.stubEnv('VITE_DEV_AUTH', 'false')
      localStorage.setItem('genlab.rol-dev', 'gerente_medico')
      const mock = mockApi({ 'GET /something': { body: {} } })
      await api('/something')
      expect(mock.mock.calls[0][1]?.headers).not.toHaveProperty('X-Dev-Role')
    })

    it('still sends the headers when VITE_DEV_AUTH is true', async () => {
      vi.stubEnv('VITE_DEV_AUTH', 'true')
      localStorage.setItem('genlab.rol-dev', 'gerente_medico')
      const mock = mockApi({ 'GET /something': { body: {} } })
      await api('/something')
      expect(mock.mock.calls[0][1]?.headers).toMatchObject({ 'X-Dev-Role': 'gerente_medico' })
    })

    it('sends nothing in a production build', async () => {
      vi.stubEnv('DEV', false)
      localStorage.setItem('genlab.rol-dev', 'gerente_medico')
      const mock = mockApi({ 'GET /something': { body: {} } })
      await api('/something')
      expect(mock.mock.calls[0][1]?.headers).not.toHaveProperty('X-Dev-Role')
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
