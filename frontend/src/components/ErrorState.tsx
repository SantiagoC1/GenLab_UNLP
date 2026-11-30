import type { ReactNode } from 'react'
import { Button } from './Button'

interface Props {
  /** Names the problem and, when possible, the way out. */
  children: ReactNode
  /** When given, a retry button is shown. */
  onRetry?: () => void
  retryLabel?: string
  retrying?: boolean
}

/** Error block for a data screen that failed to load: announced to screen readers, with retry. */
export function ErrorState({ children, onRetry, retryLabel = 'Reintentar', retrying }: Props) {
  return (
    <div
      role="alert"
      className="rounded-card border border-danger-line bg-error-soft p-4 text-sm text-error sm:p-6"
    >
      <div className="break-words">{children}</div>
      {onRetry && (
        <div className="mt-3">
          <Button variant="secondary" onClick={onRetry} loading={retrying}>
            {retryLabel}
          </Button>
        </div>
      )}
    </div>
  )
}
