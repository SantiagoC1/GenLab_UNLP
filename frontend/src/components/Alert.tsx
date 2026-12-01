import type { ReactNode } from 'react'

type Kind = 'error' | 'success' | 'info' | 'warning'

// Soft tinted surface with the status text color. Never a colored side border.
const COLORS: Record<Kind, string> = {
  error: 'border-danger-line bg-error-soft text-error',
  success: 'border-success-line bg-ok-soft text-ok',
  warning: 'border-warning-line bg-warn-soft text-warn',
  info: 'border-hair bg-panel-2 text-ink-soft',
}

// Color is never the only signal: each kind also has a symbol.
const SYMBOLS: Record<Kind, string> = { error: '!', success: '✓', warning: '!', info: 'i' }

export function Alert({
  kind = 'info',
  children,
  className = '',
}: {
  kind?: Kind
  children: ReactNode
  /** Spacing from the parent layout (margins only). */
  className?: string
}) {
  return (
    <div
      role={kind === 'error' ? 'alert' : 'status'}
      className={`flex gap-3 rounded-control border px-3 py-2.5 text-sm ${COLORS[kind]} ${className}`}
    >
      <span
        aria-hidden="true"
        className="mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full border border-current text-xs font-bold"
      >
        {SYMBOLS[kind]}
      </span>
      <div className="min-w-0 flex-1 break-words">{children}</div>
    </div>
  )
}
