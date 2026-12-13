import { useEffect, useId, useRef } from 'react'
import { Icon } from './Icon'

export interface FilterOption {
  value: string
  label: string
  /** How many results this option has: "Pagado (4)". */
  count?: number
}

export interface FilterGroup {
  id: string
  /** Names the group for screen readers: "Estado". */
  label: string
  options: FilterOption[]
  /** The values that are on. */
  value: string[]
  /** More than one option can be on at the same time. Default: one at a time. */
  multiple?: boolean
}

/**
 * Search and filters for a list, all controlled by the screen: the search box, one row of chips
 * per filter, a live count of results and "Limpiar" when anything is on.
 *
 *   <FilterBar
 *     search={q} onSearchChange={setQ} searchLabel="Buscar un estudio"
 *     filters={[{ id: 'state', label: 'Estado', value: states, multiple: true, options }]}
 *     onFilterChange={(id, values) => setFilter(id, values)}
 *     onClear={reset}
 *     resultCount={rows.length}
 *   />
 *
 * Pressing "/" anywhere on the screen (outside a field) puts the focus in the search box, and
 * Escape inside it clears it. The chips are toggle buttons (`aria-pressed`), and an active chip
 * is also told by its check mark, not only by color.
 */
export function FilterBar({
  search,
  onSearchChange,
  searchLabel = 'Buscar',
  placeholder = 'Buscar…',
  filters = [],
  onFilterChange,
  onClear,
  resultCount,
  resultNoun = ['resultado', 'resultados'],
  shortcut = true,
}: {
  search: string
  onSearchChange: (value: string) => void
  searchLabel?: string
  placeholder?: string
  filters?: FilterGroup[]
  onFilterChange?: (groupId: string, values: string[]) => void
  onClear?: () => void
  resultCount?: number
  /** Singular and plural of what is listed. */
  resultNoun?: [string, string]
  /** "/" focuses the search box. */
  shortcut?: boolean
}) {
  const input = useRef<HTMLInputElement>(null)
  const id = useId()

  useEffect(() => {
    if (!shortcut) return
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== '/' || event.ctrlKey || event.metaKey || event.altKey) return
      const target = event.target as HTMLElement | null
      if (target?.closest('input, textarea, select, [contenteditable="true"]')) return
      event.preventDefault()
      input.current?.focus()
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [shortcut])

  const toggle = (group: FilterGroup, value: string) => {
    const on = group.value.includes(value)
    const next = group.multiple
      ? on
        ? group.value.filter((v) => v !== value)
        : [...group.value, value]
      : on
        ? []
        : [value]
    onFilterChange?.(group.id, next)
  }

  const active = search.trim() !== '' || filters.some((g) => g.value.length > 0)

  return (
    <div role="search" aria-label="Buscar y filtrar" className="space-y-3">
      <div className="flex flex-wrap items-center gap-3">
        <div className="relative min-w-56 flex-1 sm:max-w-sm">
          <label htmlFor={`${id}-search`} className="sr-only">
            {searchLabel}
          </label>
          <span className="pointer-events-none absolute inset-y-0 left-3 flex items-center text-muted">
            <Icon name="search" />
          </span>
          <input
            ref={input}
            id={`${id}-search`}
            type="search"
            value={search}
            placeholder={shortcut ? `${placeholder} (/)` : placeholder}
            autoComplete="off"
            onChange={(e) => onSearchChange(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Escape' && search) {
                e.preventDefault()
                onSearchChange('')
              }
            }}
            className="min-h-11 w-full rounded-control border border-line bg-panel py-2 pr-3 pl-9 text-base text-ink placeholder:text-muted hover:border-ink-soft focus-visible:border-brand"
          />
        </div>
        {active && onClear && (
          <button
            type="button"
            onClick={onClear}
            className="press inline-flex min-h-11 items-center gap-1.5 rounded-control px-3 text-sm font-medium text-brand hover:bg-brand-soft"
          >
            <Icon name="x" size={14} />
            Limpiar
          </button>
        )}
        {resultCount !== undefined && (
          <p aria-live="polite" className="text-sm text-muted tabular-nums">
            {resultCount} {resultCount === 1 ? resultNoun[0] : resultNoun[1]}
          </p>
        )}
      </div>

      {filters.map((group) => (
        <div
          key={group.id}
          role="group"
          aria-label={group.label}
          className="flex flex-wrap items-center gap-2"
        >
          <span aria-hidden="true" className="text-sm text-muted">
            {group.label}
          </span>
          {group.options.map((option) => {
            const on = group.value.includes(option.value)
            return (
              <button
                key={option.value}
                type="button"
                aria-pressed={on}
                onClick={() => toggle(group, option.value)}
                className={`press inline-flex min-h-9 items-center gap-1.5 rounded-full border px-3 text-sm ${
                  on
                    ? 'border-brand bg-brand-soft font-semibold text-brand-strong'
                    : 'border-line bg-panel text-ink-soft hover:bg-panel-2'
                }`}
              >
                {on && <Icon name="check" size={14} />}
                {option.label}{' '}
                {option.count !== undefined && (
                  <span className="text-xs text-muted tabular-nums">({option.count})</span>
                )}
              </button>
            )
          })}
        </div>
      ))}
    </div>
  )
}
