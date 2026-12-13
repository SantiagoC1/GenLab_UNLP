import type { ReactNode } from 'react'
import { formatDateTime } from './format'
import { Icon } from './Icon'
import { TONE_CLASS, statusInfo, type StatusKind, type StatusTone } from './status'

export interface TimelineItem {
  id: string | number
  /** The state or the event ("Turno sacado"). Not needed if `status` is given. */
  title?: string
  /** A state of the map of `status.ts`: gives the title, the icon and the tone. */
  status?: { kind: StatusKind; status: string }
  tone?: StatusTone
  /** A Date or an ISO string. */
  at: Date | string
  /** Who did it. Empty when an external signal did (the laboratory, FedEx). */
  actor?: string
  note?: ReactNode
}

/**
 * The history of a study or of an authorization, one line per state: what, when, who and an
 * optional note. Most recent first by default (`order="asc"` for the story from the start). The
 * latest one is marked as the current state, with text, not only with color.
 *
 *   <Timeline label="Historial del estudio 12" items={history.map((h) => ({
 *     id: h.id, status: { kind: 'estudio', status: h.to }, at: h.changed_at, actor: h.changed_by_name,
 *   }))} />
 */
export function Timeline({
  items,
  label,
  order = 'desc',
  markCurrent = true,
}: {
  items: TimelineItem[]
  /** Names the list for screen readers. */
  label: string
  order?: 'asc' | 'desc'
  markCurrent?: boolean
}) {
  const byTime = [...items].sort((a, b) => new Date(a.at).getTime() - new Date(b.at).getTime())
  const currentId = byTime.at(-1)?.id
  const shown = order === 'asc' ? byTime : [...byTime].reverse()

  return (
    <ol aria-label={label} className="relative space-y-4 border-l border-line pl-6">
      {shown.map((item) => {
        const info = item.status ? statusInfo(item.status.kind, item.status.status) : undefined
        const tone = item.tone ?? info?.tone ?? 'neutral'
        const current = markCurrent && item.id === currentId
        const date = item.at instanceof Date ? item.at : new Date(item.at)
        const dateTime = Number.isNaN(date.getTime()) ? undefined : date.toISOString()
        return (
          <li key={item.id} aria-current={current ? 'step' : undefined} className="relative">
            <span
              aria-hidden="true"
              className={`absolute top-0 -left-[2.125rem] flex size-6 items-center justify-center rounded-full border-2 border-panel ${
                current ? 'bg-brand-solid text-on-brand' : TONE_CLASS[tone]
              }`}
            >
              <Icon name={info?.icon ?? 'circle'} size={12} />
            </span>
            <div className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
              <p
                className={`text-sm ${current ? 'font-semibold text-ink' : 'font-medium text-ink-soft'}`}
              >
                {item.title ?? info?.label ?? ''}
              </p>
              {current && (
                <span className="rounded-full bg-brand-soft px-2 py-0.5 text-xs font-medium text-brand-strong">
                  Estado actual
                </span>
              )}
            </div>
            <p className="text-xs text-muted">
              <time dateTime={dateTime}>{formatDateTime(item.at)}</time>
              {item.actor && <span> · {item.actor}</span>}
            </p>
            {item.note && <div className="mt-1 text-sm text-ink-soft">{item.note}</div>}
          </li>
        )
      })}
    </ol>
  )
}
