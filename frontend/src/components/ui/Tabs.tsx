import { useId, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'

export interface TabItem {
  id: string
  label: string
  /** A count shown next to the label ("Pendientes 3"). */
  count?: number
  disabled?: boolean
  content: ReactNode
}

/**
 * Tabs that follow the pattern of the WAI-ARIA guide: one tab in the tab order, the arrows move
 * between the tabs (and wrap), Home and End go to the first and the last, and the panel changes
 * with the focus. A disabled tab is skipped.
 *
 *   <Tabs label="Estudio 12" items={[
 *     { id: 'detail', label: 'Detalle', content: <Detail /> },
 *     { id: 'history', label: 'Historial', content: <Timeline ... /> },
 *   ]} />
 *
 * Controlled with `value` and `onChange`, or free with `defaultValue`. Only the active panel is
 * in the page unless `keepMounted` (use it when a panel holds a form that must not lose its text).
 */
export function Tabs({
  items,
  label,
  value,
  defaultValue,
  onChange,
  keepMounted = false,
}: {
  items: TabItem[]
  /** Names the group of tabs for screen readers. */
  label: string
  value?: string
  defaultValue?: string
  onChange?: (id: string) => void
  keepMounted?: boolean
}) {
  const base = useId()
  const [inner, setInner] = useState(defaultValue ?? items.find((i) => !i.disabled)?.id ?? '')
  const active = value ?? inner
  const refs = useRef<Record<string, HTMLButtonElement | null>>({})

  const select = (id: string) => {
    setInner(id)
    onChange?.(id)
    refs.current[id]?.focus()
  }

  const onKeyDown = (event: KeyboardEvent<HTMLButtonElement>) => {
    const enabled = items.filter((i) => !i.disabled)
    const at = enabled.findIndex((i) => i.id === active)
    let next: number | undefined
    if (event.key === 'ArrowRight') next = (at + 1) % enabled.length
    else if (event.key === 'ArrowLeft') next = (at - 1 + enabled.length) % enabled.length
    else if (event.key === 'Home') next = 0
    else if (event.key === 'End') next = enabled.length - 1
    if (next === undefined || enabled.length === 0) return
    event.preventDefault()
    select(enabled[next].id)
  }

  return (
    <div>
      <div
        role="tablist"
        aria-label={label}
        className="flex gap-1 overflow-x-auto border-b border-hair"
      >
        {items.map((item) => {
          const selected = item.id === active
          return (
            <button
              key={item.id}
              ref={(node) => {
                refs.current[item.id] = node
              }}
              role="tab"
              type="button"
              id={`${base}-tab-${item.id}`}
              aria-selected={selected}
              aria-controls={`${base}-panel-${item.id}`}
              tabIndex={selected ? 0 : -1}
              disabled={item.disabled}
              onClick={() => select(item.id)}
              onKeyDown={onKeyDown}
              className={`-mb-px inline-flex min-h-11 shrink-0 items-center gap-2 border-b-2 px-3 text-sm whitespace-nowrap focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-brand disabled:cursor-not-allowed disabled:text-muted ${
                selected
                  ? 'border-brand font-semibold text-brand-strong'
                  : 'border-transparent text-ink-soft hover:text-ink'
              }`}
            >
              {item.label}{' '}
              {item.count !== undefined && (
                <span className="rounded-full bg-panel-2 px-2 text-xs text-ink-soft tabular-nums">
                  {item.count}
                </span>
              )}
            </button>
          )
        })}
      </div>
      {items.map((item) => {
        const selected = item.id === active
        if (!selected && !keepMounted) return null
        return (
          <div
            key={item.id}
            role="tabpanel"
            id={`${base}-panel-${item.id}`}
            aria-labelledby={`${base}-tab-${item.id}`}
            hidden={!selected}
            tabIndex={0}
            className="pt-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand"
          >
            {item.content}
          </div>
        )
      })}
    </div>
  )
}
