import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  FOCUS_DEBOUNCE_MS,
  POLL_INTERVAL_MS,
  POLL_MAX_MS,
  useConsultaAutomatica,
} from './useConsultaAutomatica'

beforeEach(() => vi.useFakeTimers())
afterEach(() => vi.useRealTimers())

function setVisibility(state: 'visible' | 'hidden') {
  vi.spyOn(document, 'visibilityState', 'get').mockReturnValue(state)
}

describe('useConsultaAutomatica', () => {
  it('does nothing while it is not active', () => {
    const check = vi.fn()
    renderHook(() => useConsultaAutomatica({ active: false, session: 0, check }))

    act(() => {
      vi.advanceTimersByTime(POLL_MAX_MS)
      window.dispatchEvent(new Event('focus'))
      vi.advanceTimersByTime(FOCUS_DEBOUNCE_MS)
    })

    expect(check).not.toHaveBeenCalled()
  })

  it('polls every 5 seconds for at most 2 minutes', () => {
    const check = vi.fn()
    renderHook(() => useConsultaAutomatica({ active: true, session: 1, check }))

    act(() => vi.advanceTimersByTime(POLL_INTERVAL_MS - 1))
    expect(check).not.toHaveBeenCalled()
    act(() => vi.advanceTimersByTime(1))
    expect(check).toHaveBeenCalledTimes(1)

    act(() => vi.advanceTimersByTime(POLL_MAX_MS))
    const total = check.mock.calls.length
    expect(total).toBeGreaterThanOrEqual(POLL_MAX_MS / POLL_INTERVAL_MS - 1)
    expect(total).toBeLessThanOrEqual(POLL_MAX_MS / POLL_INTERVAL_MS)

    act(() => vi.advanceTimersByTime(POLL_MAX_MS))
    expect(check).toHaveBeenCalledTimes(total)
  })

  it('debounces the focus and visibility events into one check', () => {
    const check = vi.fn()
    renderHook(() => useConsultaAutomatica({ active: true, session: 1, check }))

    act(() => {
      window.dispatchEvent(new Event('focus'))
      document.dispatchEvent(new Event('visibilitychange'))
      vi.advanceTimersByTime(FOCUS_DEBOUNCE_MS - 1)
    })
    expect(check).not.toHaveBeenCalled()
    act(() => vi.advanceTimersByTime(1))
    expect(check).toHaveBeenCalledTimes(1)
  })

  it('ignores the tab going to the background', () => {
    const check = vi.fn()
    renderHook(() => useConsultaAutomatica({ active: true, session: 1, check }))

    setVisibility('hidden')
    act(() => {
      document.dispatchEvent(new Event('visibilitychange'))
      vi.advanceTimersByTime(FOCUS_DEBOUNCE_MS)
    })

    expect(check).not.toHaveBeenCalled()
    vi.restoreAllMocks()
  })

  it('stops when it turns inactive and on unmount', () => {
    const check = vi.fn()
    const { rerender, unmount } = renderHook(
      ({ active }) => useConsultaAutomatica({ active, session: 1, check }),
      { initialProps: { active: true } },
    )

    rerender({ active: false })
    act(() => {
      vi.advanceTimersByTime(POLL_INTERVAL_MS * 3)
      window.dispatchEvent(new Event('focus'))
      vi.advanceTimersByTime(FOCUS_DEBOUNCE_MS)
    })
    expect(check).not.toHaveBeenCalled()

    rerender({ active: true })
    window.dispatchEvent(new Event('focus'))
    unmount()
    act(() => vi.advanceTimersByTime(POLL_MAX_MS))
    expect(check).not.toHaveBeenCalled()
  })

  it('restarts the 2 minute window with a new session', () => {
    const check = vi.fn()
    const { rerender } = renderHook(
      ({ session }) => useConsultaAutomatica({ active: true, session, check }),
      { initialProps: { session: 1 } },
    )
    act(() => vi.advanceTimersByTime(POLL_MAX_MS))
    const first = check.mock.calls.length

    rerender({ session: 2 })
    act(() => vi.advanceTimersByTime(POLL_INTERVAL_MS))
    expect(check).toHaveBeenCalledTimes(first + 1)
  })
})
