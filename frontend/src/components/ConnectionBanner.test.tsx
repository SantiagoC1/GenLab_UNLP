import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { api } from '../lib/api'
import {
  POLL_INTERVAL_MS,
  RESTORED_VISIBLE_MS,
  reportNetworkFailure,
  resetConnection,
} from '../lib/connection'
import { ConnectionBanner } from './ConnectionBanner'

const NOTICE = 'No pudimos conectar con el servidor. Reintentando…'

/** A fetch that answers like a live server, or fails like a dead one, depending on `server.up`. */
function stubServer(server: { up: boolean; health?: boolean }) {
  const mock = vi.fn(async (input: RequestInfo | URL) => {
    if (!server.up) throw new TypeError('Failed to fetch')
    const isHealth = String(input).endsWith('/health')
    if (isHealth && server.health === false) return new Response('{}', { status: 500 })
    return new Response(JSON.stringify(isHealth ? { estado: 'ok' } : {}), { status: 200 })
  })
  vi.stubGlobal('fetch', mock)
  return mock
}

describe('ConnectionBanner', () => {
  beforeEach(() => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    resetConnection()
  })
  afterEach(() => {
    resetConnection()
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  it('shows nothing while the server answers', async () => {
    stubServer({ up: true })
    render(<ConnectionBanner />)
    await api('/something')
    expect(screen.queryByText(NOTICE)).not.toBeInTheDocument()
  })

  it('does not show when a request fails but /health answers', async () => {
    const mock = vi.fn(async (input: RequestInfo | URL) => {
      if (String(input).endsWith('/health')) return new Response('{}', { status: 200 })
      throw new TypeError('Failed to fetch')
    })
    vi.stubGlobal('fetch', mock)
    render(<ConnectionBanner />)
    await expect(api('/something')).rejects.toThrow()
    await act(() => vi.advanceTimersByTimeAsync(100))
    expect(screen.queryByText(NOTICE)).not.toBeInTheDocument()
  })

  it('appears when the request and /health fail, then hides itself when the server is back', async () => {
    const server = { up: false }
    stubServer(server)
    render(<ConnectionBanner />)
    await expect(api('/something')).rejects.toThrow()
    expect(await screen.findByText(NOTICE)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Reintentar' })).toBeInTheDocument()

    server.up = true
    await act(() => vi.advanceTimersByTimeAsync(POLL_INTERVAL_MS))
    expect(screen.queryByText(NOTICE)).not.toBeInTheDocument()
    expect(screen.getByText('Conexión restablecida')).toBeInTheDocument()

    await act(() => vi.advanceTimersByTimeAsync(RESTORED_VISIBLE_MS))
    expect(screen.queryByText('Conexión restablecida')).not.toBeInTheDocument()
  })

  it('shows a single notice and polls /health once at a time when many requests fail together', async () => {
    const server = { up: false }
    const mock = stubServer(server)
    render(<ConnectionBanner />)
    await Promise.allSettled([api('/a'), api('/b'), api('/c'), reportNetworkFailure()])
    await screen.findByText(NOTICE)
    expect(screen.getAllByText(NOTICE)).toHaveLength(1)
    const healthCalls = () => mock.mock.calls.filter(([url]) => String(url).endsWith('/health'))
    expect(healthCalls()).toHaveLength(1)

    await act(() => vi.advanceTimersByTimeAsync(POLL_INTERVAL_MS))
    expect(healthCalls()).toHaveLength(2)
  })

  it('the retry button checks right away', async () => {
    const server = { up: false }
    stubServer(server)
    render(<ConnectionBanner />)
    await expect(api('/something')).rejects.toThrow()
    await screen.findByText(NOTICE)

    server.up = true
    await userEvent
      .setup({ advanceTimers: vi.advanceTimersByTime })
      .click(screen.getByRole('button', { name: 'Reintentar' }))
    expect(await screen.findByText('Conexión restablecida')).toBeInTheDocument()
  })

  it('a timeout does not mark the server as down', async () => {
    const mock = vi.fn(
      (_input: RequestInfo | URL, init?: RequestInit) =>
        new Promise<Response>((_resolve, reject) => {
          init?.signal?.addEventListener('abort', () =>
            reject(new DOMException('Aborted', 'AbortError')),
          )
        }),
    )
    vi.stubGlobal('fetch', mock)
    render(<ConnectionBanner />)
    const pending = expect(api('/slow')).rejects.toThrow()
    await act(() => vi.advanceTimersByTimeAsync(60_000))
    await pending
    expect(screen.queryByText(NOTICE)).not.toBeInTheDocument()
    expect(mock).toHaveBeenCalledTimes(1)
  })
})
