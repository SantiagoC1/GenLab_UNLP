import type { ReactNode } from 'react'
import { Icon, type IconName } from './Icon'

/**
 * Says what is empty and what to do next. The title is the fact ("No hay estudios sin
 * presupuesto"), the description the reason or the way out, and `action` the next step.
 *
 *   <EmptyState title="No hay autorizaciones pendientes" description="Aparecen cuando un paciente elige una obra social." />
 */
export function EmptyState({
  title,
  description,
  icon = 'inbox',
  action,
  compact = false,
}: {
  title: ReactNode
  description?: ReactNode
  icon?: IconName
  /** The next step (a Button or a link). */
  action?: ReactNode
  /** Less padding, for a list or a table that is empty inside a screen. */
  compact?: boolean
}) {
  return (
    <div
      className={`flex flex-col items-center rounded-card border border-dashed border-line bg-panel text-center ${
        compact ? 'gap-1.5 p-5' : 'gap-2 p-8 sm:p-10'
      }`}
    >
      <span className="flex size-10 items-center justify-center rounded-full bg-panel-2 text-muted">
        <Icon name={icon} size={20} />
      </span>
      <p className="font-medium text-ink">{title}</p>
      {description && <p className="max-w-prose text-sm text-muted">{description}</p>}
      {action && <div className="mt-2 flex flex-wrap justify-center gap-2">{action}</div>}
    </div>
  )
}
