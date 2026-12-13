import { Link } from 'react-router-dom'
import { Icon } from './Icon'
import { Skeleton } from './Skeleton'

export interface StatCardProps {
  /** What is counted, as a plural noun phrase: "Estudios sin presupuesto". */
  label: string
  /** The count. `undefined` with `loading` false means it could not be loaded. */
  count?: number
  loading?: boolean
  /** Where to work on them. Makes the whole counter a link. */
  to?: string
  /** What it says when there is nothing to do. */
  emptyLabel?: string
}

/**
 * One counter of what is pending, with three states besides the number: loading (a skeleton),
 * empty (an icon and "Nada pendiente", because zero is good news) and unavailable. Whether
 * there is something to do is told by the icon and the text, not by color alone.
 *
 *   <StatCard label="Estudios sin presupuesto" count={3} to="/administrativo_laboratorio/presupuestos" />
 */
export function StatCard({
  label,
  count,
  loading = false,
  to,
  emptyLabel = 'Nada pendiente',
}: StatCardProps) {
  const unavailable = !loading && count === undefined
  const empty = !loading && count === 0
  const body = (
    <>
      <span className="flex items-baseline gap-2">
        {loading ? (
          <>
            <span role="status" className="sr-only">
              Cargando {label}
            </span>
            <Skeleton className="h-7 w-10" />
          </>
        ) : unavailable ? (
          <span className="text-2xl font-semibold text-muted tabular-nums" aria-label="Sin dato">
            –
          </span>
        ) : (
          <span className="text-2xl font-semibold text-ink tabular-nums">{count}</span>
        )}
        <span className="text-sm text-ink-soft">{label}</span>
      </span>
      <span className="mt-0.5 flex items-center gap-1 text-xs text-muted">
        {empty && (
          <>
            <Icon name="check" size={12} />
            {emptyLabel}
          </>
        )}
        {!empty && !loading && !unavailable && count! > 0 && (
          <>
            <Icon name="clock" size={12} />
            {to ? 'Para revisar' : 'Pendientes'}
          </>
        )}
        {unavailable && 'No se pudo cargar'}
      </span>
    </>
  )
  const base = 'flex min-h-11 flex-col justify-center rounded-control px-4 py-2'
  return to ? (
    <Link
      to={to}
      className={`${base} hover:bg-panel-2 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand`}
    >
      {body}
    </Link>
  ) : (
    <div className={base}>{body}</div>
  )
}

/**
 * The counters of a screen or of a role, in one strip with dividers (not a grid of identical
 * cards: they are numbers to read at a glance, not things to open).
 *
 *   <WorkQueueSummary label="Pendientes del laboratorio" items={[
 *     { id: 'budget', label: 'Estudios sin presupuesto', count: 3, to: '...' },
 *     { id: 'auth', label: 'Autorizaciones por registrar', loading: true },
 *   ]} />
 */
export function WorkQueueSummary({
  label = 'Pendientes',
  items,
}: {
  label?: string
  items: Array<StatCardProps & { id: string }>
}) {
  return (
    <section aria-label={label}>
      <ul className="flex flex-wrap divide-x divide-hair rounded-card border border-hair bg-panel py-1 shadow-card">
        {items.map(({ id, ...card }) => (
          <li key={id} className="min-w-44 flex-1">
            <StatCard {...card} />
          </li>
        ))}
      </ul>
    </section>
  )
}
