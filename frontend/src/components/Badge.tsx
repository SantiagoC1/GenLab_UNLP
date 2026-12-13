import type { ReactNode } from 'react'

export type BadgeTone = 'neutral' | 'brand' | 'ok' | 'warn' | 'error' | 'info'

const TONES: Record<BadgeTone, string> = {
  neutral: 'bg-panel-2 text-ink-soft',
  brand: 'bg-brand-soft text-brand-strong',
  ok: 'bg-ok-soft text-ok',
  warn: 'bg-warn-soft text-warn',
  error: 'bg-error-soft text-error',
  info: 'bg-info-soft text-info',
}

/** Status chip. The label is always text, so color is never the only signal. */
export function Badge({ tone = 'neutral', children }: { tone?: BadgeTone; children: ReactNode }) {
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${TONES[tone]}`}
    >
      {children}
    </span>
  )
}
