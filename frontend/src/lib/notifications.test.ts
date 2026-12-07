import {
  getNotifications,
  getNotification,
  getPendingNotifications,
  type Notification,
} from './notifications'

import { clearSession, saveSession } from './session'

import { mockApi } from '../test-utils'

const notification: Notification = {
  id: 1,
  study_id: 123,
  message: 'Study result available.',
  is_read: false,
  created_at: '2026-12-01T15:00:00Z',
}

describe('notifications API', () => {
  beforeEach(() => {
    clearSession()
    localStorage.clear()
  })

  afterEach(() => {
    clearSession()
    localStorage.clear()
    vi.unstubAllGlobals()
    vi.unstubAllEnvs()
  })

  it('retrieves notifications from the official endpoint', async () => {
    const mock = mockApi({
      'GET /avisos': {
        body: [notification],
      },
    })

    const result = await getNotifications()

    expect(result).toEqual([notification])

    const requestUrl = new URL(String(mock.mock.calls[0][0]))

    expect(requestUrl.pathname).toBe('/avisos')
    expect(requestUrl.searchParams.get('limit')).toBe('50')
    expect(requestUrl.searchParams.get('offset')).toBe('0')
  })

  it('returns an empty notification list', async () => {
    mockApi({
      'GET /avisos': {
        body: [],
      },
    })

    expect(await getNotifications()).toEqual([])
  })

  it('supports pagination', async () => {
    const mock = mockApi({
      'GET /avisos': {
        body: [notification],
      },
    })

    expect(await getNotifications(20, 40)).toEqual([notification])

    const requestUrl = new URL(String(mock.mock.calls[0][0]))

    expect(requestUrl.pathname).toBe('/avisos')
    expect(requestUrl.searchParams.get('limit')).toBe('20')
    expect(requestUrl.searchParams.get('offset')).toBe('40')
  })

  it('retrieves the pending notification count', async () => {
    mockApi({
      'GET /avisos/pendientes': {
        body: { count: 3 },
      },
    })

    expect(await getPendingNotifications()).toEqual({
      count: 3,
    })
  })

  it('supports zero pending notifications', async () => {
    mockApi({
      'GET /avisos/pendientes': {
        body: { count: 0 },
      },
    })

    expect(await getPendingNotifications()).toEqual({
      count: 0,
    })
  })

  it('retrieves a notification by its identifier', async () => {
    mockApi({
      'GET /avisos/1': {
        body: notification,
      },
    })

    expect(await getNotification(1)).toEqual(notification)
  })

  it('supports notifications without an associated study', async () => {
    const generalNotification = {
      ...notification,
      study_id: null,
    }

    mockApi({
      'GET /avisos/1': {
        body: generalNotification,
      },
    })

    expect(await getNotification(1)).toEqual(generalNotification)
  })

  it('propagates backend errors', async () => {
    mockApi({
      'GET /avisos/999': {
        status: 404,
        body: {
          detail: 'Notification not found.',
        },
      },
    })

    await expect(getNotification(999)).rejects.toThrow('Notification not found.')
  })

  it('uses the authenticated session token', async () => {
    saveSession({
      token: 'test-token',
      rol: 'paciente',
      mustChangePassword: false,
    })

    const mock = mockApi({
      'GET /avisos/pendientes': {
        body: { count: 0 },
      },
    })

    await getPendingNotifications()

    expect(mock.mock.calls[0][1]?.headers).toMatchObject({
      Authorization: 'Bearer test-token',
    })
  })

    it('does not send legacy development authentication headers', async () => {
    vi.stubEnv('DEV', true)
    vi.stubEnv('VITE_DEV_AUTH', 'true')

    localStorage.setItem('genlab.rol-dev', 'transportista')
    localStorage.setItem('genlab.user-dev', 'transportista.demo@example.com')

    const mock = mockApi({
      'GET /avisos/pendientes': {
        body: { count: 0 },
      },
    })

    await getPendingNotifications()

    const headers = new Headers(mock.mock.calls[0][1]?.headers)

    expect(headers.has('X-Dev-Role')).toBe(false)
    expect(headers.has('X-Dev-User')).toBe(false)
    expect(headers.has('Authorization')).toBe(false)
  })

  it('uses the authenticated session instead of legacy development settings', async () => {
    vi.stubEnv('DEV', true)
    vi.stubEnv('VITE_DEV_AUTH', 'true')

    localStorage.setItem('genlab.rol-dev', 'transportista')
    localStorage.setItem('genlab.user-dev', 'transportista.demo@example.com')

    saveSession({
      token: 'authenticated-patient-token',
      rol: 'paciente',
      mustChangePassword: false,
    })

    const mock = mockApi({
      'GET /avisos': {
        body: [],
      },
    })

    await getNotifications()

    const headers = new Headers(mock.mock.calls[0][1]?.headers)

    expect(headers.get('Authorization')).toBe(
      'Bearer authenticated-patient-token',
    )

    expect(headers.has('X-Dev-Role')).toBe(false)
    expect(headers.has('X-Dev-User')).toBe(false)
  })})