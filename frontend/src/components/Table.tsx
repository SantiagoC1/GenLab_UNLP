import type { ReactNode } from 'react'

/**
 * Table inside its own scroll box, so a wide table scrolls there and never makes the page scroll
 * sideways. The caption is visually hidden but gives the table a name.
 */
export function Table({ caption, children }: { caption: string; children: ReactNode }) {
  return (
    <div className="overflow-x-auto rounded-card border border-hair bg-panel shadow-card">
      <table className="w-full min-w-max border-collapse text-left text-sm">
        <caption className="sr-only">{caption}</caption>
        {children}
      </table>
    </div>
  )
}

export const TH_CLASS =
  'border-b border-hair bg-panel-2 px-4 py-2.5 text-xs font-semibold text-muted'
export const TD_CLASS = 'border-b border-hair px-4 py-3 text-ink'
