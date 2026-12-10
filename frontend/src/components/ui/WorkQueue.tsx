import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { EmptyState } from './EmptyState'
import { Icon, type IconName } from './Icon'
import { SkeletonRows } from './Skeleton'
import { Button } from '../Button'

export interface WorkQueueItem {
  id: string | number
  title: ReactNode
  /** A second line: who, when, how many. */
  meta?: ReactNode
  /** Usually a `StatusBadge`. */
  status?: ReactNode
  /** What to do about it. Without it the row only informs. */
  action?: { label: string; to: string; ariaLabel?: string }
}

/**
 * A queue of things to work through, one row each, with the way to act on it at the end of the
 * row. It has its own loading (a skeleton), error (with retry) and empty states, so a screen only
 * says what the rows are.
 *
 *   <WorkQueue
 *     label="Estudios sin presupuesto"
 *     items={[{ id: 4, title: 'Estudio 4 · Paula Ramos', action: { label: 'Emitir', to: '/…' } }]}
 *     empty="No hay estudios sin presupuesto."
 *   />
 */
export function WorkQueue({
  label,
  items,
  loading = false,
  error = null,
  onRetry,
  empty,
  emptyDescription,
  emptyAction,
}: {
  /** Names the list for screen readers. */
  label: string
  items: WorkQueueItem[]
  loading?: boolean
  error?: string | null
  onRetry?: () => void
  empty: string
  emptyDescription?: ReactNode
  emptyAction?: ReactNode
}) {
  if (loading) return <SkeletonRows rows={3} label={`Cargando ${label.toLowerCase()}…`} />
  if (error) {
    return (
      <div
        role="alert"
        className="space-y-3 rounded-card border border-danger-line bg-error-soft p-4 text-sm text-error"
      >
        <p className="flex items-start gap-2">
          <Icon name="warning" size={18} className="mt-0.5" />
          <span>{error}</span>
        </p>
        {onRetry && (
          <Button variant="secondary" onClick={onRetry}>
            Reintentar
          </Button>
        )}
      </div>
    )
  }
  if (items.length === 0) {
    return (
      <EmptyState
        compact
        title={empty}
        description={emptyDescription}
        action={emptyAction}
        icon="check"
      />
    )
  }
  return (
    <ul
      aria-label={label}
      className="divide-y divide-hair rounded-card border border-hair bg-panel shadow-card"
    >
      {items.map((item) => (
        <li
          key={item.id}
          className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 px-4 py-3"
        >
          <div className="min-w-0 flex-1">
            <p className="font-medium text-ink">{item.title}</p>
            {item.meta && <p className="text-sm text-muted">{item.meta}</p>}
          </div>
          <div className="flex flex-wrap items-center gap-3">
            {item.status}
            {item.action && (
              <Link
                to={item.action.to}
                aria-label={item.action.ariaLabel}
                className="press inline-flex min-h-11 items-center justify-center gap-1 rounded-control border border-line bg-panel px-4 py-2 text-sm font-medium text-ink hover:bg-panel-2 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand"
              >
                {item.action.label}
                <Icon name="chevronRight" size={14} />
              </Link>
            )}
          </div>
        </li>
      ))}
    </ul>
  )
}

export interface QuickLinkItem {
  to: string
  label: string
  icon: IconName
  hint?: string
}

/** Shortcuts to the screens a role uses most: an icon, the name and, if useful, a hint. */
export function QuickLinks({
  label = 'Accesos directos',
  items,
}: {
  label?: string
  items: QuickLinkItem[]
}) {
  return (
    <nav aria-label={label}>
      <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {items.map((item) => (
          <li key={item.to}>
            <Link
              to={item.to}
              className="flex min-h-11 items-center gap-3 rounded-card border border-hair bg-panel p-3 shadow-card hover:bg-panel-2 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand"
            >
              <span className="flex size-9 shrink-0 items-center justify-center rounded-control bg-brand-soft text-brand-strong">
                <Icon name={item.icon} size={18} />
              </span>
              <span className="min-w-0">
                <span className="block text-sm font-medium text-ink">{item.label}</span>
                {item.hint && <span className="block text-xs text-muted">{item.hint}</span>}
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  )
}

/** A titled block of a home screen. */
export function HomeSection({
  title,
  children,
  aside,
}: {
  title: string
  children: ReactNode
  /** A link or button at the right of the title ("Ver todos"). */
  aside?: ReactNode
}) {
  return (
    <section className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-subtitle font-semibold text-ink">{title}</h2>
        {aside}
      </div>
      {children}
    </section>
  )
}
