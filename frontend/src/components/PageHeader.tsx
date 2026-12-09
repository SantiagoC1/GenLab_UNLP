import type { ReactNode } from 'react'

interface Props {
  title: string
  /** Internal scenario reference. Accepted so screens keep compiling, but never rendered. */
  reference?: string
  /** One line under the title that says what the screen is for. */
  description?: string
  /** The screen's primary action, aligned to the right of the title (wraps below on mobile). */
  actions?: ReactNode
  children?: ReactNode
}

/** The title block every screen starts with: h1, optional description and primary action. */
export function PageHeader({ title, description, actions, children }: Props) {
  return (
    <header className="mb-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between sm:gap-x-4">
        <div className="min-w-0">
          <h1 className="text-title font-semibold text-ink">{title}</h1>
          {description && <p className="mt-1 max-w-prose text-sm text-muted">{description}</p>}
        </div>
        {actions && (
          <div className="flex flex-wrap gap-2 sm:shrink-0 sm:justify-end">{actions}</div>
        )}
      </div>
      {children}
    </header>
  )
}
