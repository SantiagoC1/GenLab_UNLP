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

  it('uses the selected development role', async () => {
    vi.stubEnv('DEV', true)
    vi.stubEnv('VITE_DEV_AUTH', 'true')

    localStorage.setItem('genlab.rol-dev', 'transportista')

    const mock = mockApi({
      'GET /avisos/pendientes': {
        body: { count: 0 },
      },
    })

    await getPendingNotifications()

    expect(mock.mock.calls[0][1]?.headers).toMatchObject({
      'X-Dev-Role': 'transportista',
    })
  })

  it('uses the selected persistent development account', async () => {
    vi.stubEnv('DEV', true)
    vi.stubEnv('VITE_DEV_AUTH', 'true')

    localStorage.setItem('genlab.rol-dev', 'paciente')

    localStorage.setItem('genlab.user-dev', 'paciente.demo@example.com')

    const mock = mockApi({
      'GET /avisos': {
        body: [],
      },
    })

    await getNotifications()

    expect(mock.mock.calls[0][1]?.headers).toMatchObject({
      'X-Dev-Role': 'paciente',
      'X-Dev-User': 'paciente.demo@example.com',
    })
  })
})
