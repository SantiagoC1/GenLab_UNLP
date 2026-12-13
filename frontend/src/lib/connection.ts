import { API_URL } from './api'

/**
 * Connection state of the backend, shared by the whole app. A request that fails at network level
 * calls `reportNetworkFailure`; the server is only considered down when GET /health fails too.
 * While it is down a single poll runs, and the state goes back to normal when /health answers.
 */
export type ConnectionStatus = 'ok' | 'down' | 'restored'

export interface ConnectionSnapshot {
  status: ConnectionStatus
  /** A check of /health is in flight (the retry button shows it). */
  checking: boolean
}

export const POLL_INTERVAL_MS = 12_000
export const RESTORED_VISIBLE_MS = 3_000
const HEALTH_TIMEOUT_MS = 5_000

let snapshot: ConnectionSnapshot = { status: 'ok', checking: false }
let pollTimer: ReturnType<typeof setInterval> | null = null
let restoredTimer: ReturnType<typeof setTimeout> | null = null
let inFlight: Promise<boolean> | null = null
const listeners = new Set<() => void>()

function update(next: Partial<ConnectionSnapshot>): void {
  snapshot = { ...snapshot, ...next }
  listeners.forEach((listener) => listener())
}

export function subscribeConnection(listener: () => void): () => void {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

/** Read again after an await: the state may have changed meanwhile. */
function isDown(): boolean {
  return snapshot.status === 'down'
}

export function getConnectionSnapshot(): ConnectionSnapshot {
  return snapshot
}

/** One GET /health at a time: concurrent callers share the same check. */
function probeHealth(): Promise<boolean> {
  if (inFlight) return inFlight
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), HEALTH_TIMEOUT_MS)
  inFlight = fetch(`${API_URL}/health`, { signal: controller.signal })
    .then((response) => response.ok)
    .catch(() => false)
    .finally(() => {
      clearTimeout(timer)
      inFlight = null
    })
  return inFlight
}

function markDown(): void {
  if (restoredTimer) clearTimeout(restoredTimer)
  restoredTimer = null
  update({ status: 'down' })
  if (!pollTimer) pollTimer = setInterval(() => void checkConnection(), POLL_INTERVAL_MS)
}

function markRestored(): void {
  if (pollTimer) clearInterval(pollTimer)
  pollTimer = null
  update({ status: 'restored' })
  restoredTimer = setTimeout(() => {
    restoredTimer = null
    update({ status: 'ok' })
  }, RESTORED_VISIBLE_MS)
}

/** Checks /health now. Used by the poll and by the retry button. */
export async function checkConnection(): Promise<void> {
  if (!isDown()) return
  update({ checking: true })
  const alive = await probeHealth()
  update({ checking: false })
  if (alive && isDown()) markRestored()
}

/**
 * A request failed without any answer (TypeError from fetch). Confirms with /health before showing
 * anything, so a single failed request to a live server never raises the notice.
 */
export async function reportNetworkFailure(): Promise<void> {
  if (isDown()) return
  const alive = await probeHealth()
  if (!alive && !isDown()) markDown()
}

/** Back to the initial state. Tests only. */
export function resetConnection(): void {
  if (pollTimer) clearInterval(pollTimer)
  if (restoredTimer) clearTimeout(restoredTimer)
  pollTimer = null
  restoredTimer = null
  inFlight = null
  snapshot = { status: 'ok', checking: false }
  listeners.forEach((listener) => listener())
}
