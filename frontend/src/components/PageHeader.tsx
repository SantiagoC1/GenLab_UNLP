import type { ReactNode } from 'react'

interface Props {
  title: string
  /** Internal scenario reference. Only shown in development, never to the user. */
  reference?: string
  /** One line under the title that says what the screen is for. */
  description?: string
  /** The screen's primary action, aligned to the right of the title (wraps below on mobile). */
  actions?: ReactNode
  children?: ReactNode
}

/** The title block every screen starts with: h1, optional description and primary action. */
export function PageHeader({ title, reference, description, actions, children }: Props) {
  return (
    <header className="mb-6">
      <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-3">
        <div className="min-w-0">
          <h1 className="text-title font-semibold text-ink">{title}</h1>
          {description && <p className="mt-1 text-sm text-muted">{description}</p>}
          {import.meta.env.DEV && reference && (
            <p className="mt-1 text-sm text-muted">{reference}</p>
          )}
        </div>
        {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
      </div>
      {children}
    </header>
  )
}
