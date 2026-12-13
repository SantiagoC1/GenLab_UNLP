import { useSyncExternalStore } from 'react'
import { checkConnection, getConnectionSnapshot, subscribeConnection } from '../lib/connection'
import { Button } from './Button'

/**
 * Notice at the top of the screen while the server does not answer. Mounted once at the root of
 * the app; the state it shows is shared, so many failing requests raise a single notice.
 */
export function ConnectionBanner() {
  const { status, checking } = useSyncExternalStore(subscribeConnection, getConnectionSnapshot)
  if (status === 'ok') return null

  if (status === 'restored') {
    return (
      <div
        role="status"
        className="sticky top-0 z-[60] border-b border-success-line bg-ok-soft px-4 py-2 text-sm font-medium text-ok"
      >
        Conexión restablecida
      </div>
    )
  }

  return (
    <div
      role="alert"
      className="sticky top-0 z-[60] flex flex-wrap items-center justify-between gap-2 border-b border-warning-line bg-warn-soft px-4 py-2 text-sm text-warn"
    >
      <span className="min-w-0 break-words">
        No pudimos conectar con el servidor. Reintentando…
      </span>
      <Button variant="secondary" onClick={() => void checkConnection()} loading={checking}>
        Reintentar
      </Button>
    </div>
  )
}
