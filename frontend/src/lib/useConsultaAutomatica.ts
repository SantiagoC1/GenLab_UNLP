import { useEffect, useRef } from 'react'

/** How often the payment is looked up while the checkout tab is open. */
export const POLL_INTERVAL_MS = 5_000
/** After this long the automatic check gives up; the manual button stays. */
export const POLL_MAX_MS = 120_000
/** Focus and visibility events often come in bursts: only the last one triggers a check. */
export const FOCUS_DEBOUNCE_MS = 400

interface Options {
  /** True while a checkout tab was opened and the payment is not resolved yet. */
  active: boolean
  /** Changes each time a new checkout is opened, to restart the 2 minute window. */
  session: number
  /** The same lookup as the "Ya pagué" button. */
  check: () => void
}

/**
 * Looks the payment up by itself while the patient pays in the other tab: when this tab gets the
 * focus back (debounced) and every 5 seconds for at most 2 minutes. Everything stops when `active`
 * turns false and on unmount.
 */
export function useConsultaAutomatica({ active, session, check }: Options) {
  const checkRef = useRef(check)
  useEffect(() => {
    checkRef.current = check
  })

  useEffect(() => {
    if (!active) return

    const run = () => checkRef.current()
    const interval = window.setInterval(run, POLL_INTERVAL_MS)
    const stop = window.setTimeout(() => window.clearInterval(interval), POLL_MAX_MS)

    let debounce: number | undefined
    const onReturn = () => {
      if (document.visibilityState === 'hidden') return
      window.clearTimeout(debounce)
      debounce = window.setTimeout(run, FOCUS_DEBOUNCE_MS)
    }
    window.addEventListener('focus', onReturn)
    document.addEventListener('visibilitychange', onReturn)

    return () => {
      window.clearInterval(interval)
      window.clearTimeout(stop)
      window.clearTimeout(debounce)
      window.removeEventListener('focus', onReturn)
      document.removeEventListener('visibilitychange', onReturn)
    }
  }, [active, session])
}
