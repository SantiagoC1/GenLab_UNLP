import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { Icon } from './Icon'

export interface Breadcrumb {
  label: string
  /** Where it goes. The last one is the current page and has no link. */
  to?: string
}

/**
 * The top of a screen: breadcrumbs, the title, a line saying what the screen is for, the actions
 * and, under them, whatever gives context (usually a `WorkQueueSummary`).
 *
 *   <PageHeader
 *     title="Emitir el presupuesto"
 *     description="Estudios creados que todavía no tienen presupuesto."
 *     breadcrumbs={[{ label: 'Inicio', to: '/' }, { label: 'Presupuestos' }]}
 *     primaryAction={<Button>Emitir</Button>}
 *     secondaryActions={<Button variant="secondary">Actualizar</Button>}
 *   >
 *     <WorkQueueSummary items={...} />
 *   </PageHeader>
 *
 * The primary action goes last, which is where the eye ends in a row of buttons; on a narrow
 * screen the actions wrap under the title. Needs a Router (the breadcrumbs are links).
 */
export function PageHeader({
  title,
  description,
  breadcrumbs,
  primaryAction,
  secondaryActions,
  children,
}: {
  title: string
  /** Internal scenario reference. Accepted for compatibility with the old header, never rendered. */
  reference?: string
  description?: ReactNode
  breadcrumbs?: Breadcrumb[]
  primaryAction?: ReactNode
  secondaryActions?: ReactNode
  children?: ReactNode
}) {
  return (
    <header className="mb-6 space-y-3">
      {breadcrumbs && breadcrumbs.length > 0 && (
        <nav aria-label="Ruta de navegación">
          <ol className="flex flex-wrap items-center gap-1 text-sm text-muted">
            {breadcrumbs.map((crumb, index) => {
              const last = index === breadcrumbs.length - 1
              return (
                <li key={`${crumb.label}-${index}`} className="flex items-center gap-1">
                  {crumb.to && !last ? (
                    <Link
                      to={crumb.to}
                      className="rounded-control px-1 underline-offset-2 hover:text-ink hover:underline"
                    >
                      {crumb.label}
                    </Link>
                  ) : (
                    <span
                      aria-current={last ? 'page' : undefined}
                      className={last ? 'text-ink-soft' : ''}
                    >
                      {crumb.label}
                    </span>
                  )}
                  {!last && <Icon name="chevronRight" size={14} />}
                </li>
              )
            })}
          </ol>
        </nav>
      )}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between sm:gap-x-4">
        <div className="min-w-0">
          <h1 className="text-title font-semibold text-ink">{title}</h1>
          {description && <p className="mt-1 max-w-prose text-sm text-muted">{description}</p>}
        </div>
        {(secondaryActions || primaryAction) && (
          <div className="flex flex-wrap items-center gap-2 sm:shrink-0 sm:justify-end">
            {secondaryActions}
            {primaryAction}
          </div>
        )}
      </div>
      {children}
    </header>
  )
}
