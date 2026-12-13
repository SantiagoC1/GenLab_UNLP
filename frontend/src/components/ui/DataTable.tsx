import {
  useEffect,
  useMemo,
  useRef,
  useState,
  useSyncExternalStore,
  type KeyboardEvent,
  type MouseEvent,
  type ReactNode,
} from 'react'
import { Button } from '../Button'
import { EmptyState } from './EmptyState'
import { Icon } from './Icon'
import { Skeleton, SkeletonRows } from './Skeleton'

export type RowId = string | number
export type Density = 'comfortable' | 'compact'
export type SortDirection = 'asc' | 'desc'
export type SortState = { id: string; direction: SortDirection } | null

export interface Column<T> {
  id: string
  header: string
  cell: (row: T) => ReactNode
  /** Makes the column sortable: the value rows are compared by. Numbers, dates and text are understood. */
  sortValue?: (row: T) => string | number | Date | null | undefined
  align?: 'start' | 'end'
  /** In the card layout (narrow screens) this column is the title of the card. Default: the first one. */
  primary?: boolean
  /** Left out of the card layout (for example a column of buttons). */
  hideInCards?: boolean
}

export interface DataTableProps<T> {
  /** Names the table for screen readers (it is not shown). */
  caption: string
  columns: Column<T>[]
  rows: T[]
  getRowId: (row: T) => RowId

  /** Click or Enter on a row. Makes rows focusable. */
  onRowClick?: (row: T) => void
  /** The row that is open in the detail next to the list. */
  activeRowId?: RowId | null

  /** Adds a column of checkboxes and "select all". */
  selectable?: boolean
  selectedIds?: ReadonlySet<RowId>
  onSelectionChange?: (ids: Set<RowId>) => void
  /** The accessible name of the checkbox of a row: "Seleccionar el estudio 12". */
  selectionLabel?: (row: T) => string

  sort?: SortState
  defaultSort?: SortState
  onSortChange?: (sort: SortState) => void

  density?: Density
  defaultDensity?: Density
  onDensityChange?: (density: Density) => void
  /** Shows the comfortable / compact switch above the table. */
  densityToggle?: boolean

  loading?: boolean
  loadingRows?: number
  /** A message: shows the error state, with a retry button if `onRetry` is given. */
  error?: string | null
  onRetry?: () => void
  /** What to show when there are no rows (an `EmptyState`). */
  empty?: ReactNode

  /** `auto` collapses to cards under the `md` breakpoint. */
  layout?: 'auto' | 'table' | 'cards'
  /** A Tailwind max height class (`max-h-96`): the table scrolls inside and its header stays. */
  maxHeightClass?: string
}

/**
 * A list of records to work through: sortable columns, a sticky header, rows you can open or
 * select, a dense mode, and a state for loading, for empty and for error built in. Under `md` it
 * becomes a list of cards with the same data, a sort control and the same keyboard use.
 *
 *   <DataTable
 *     caption="Estudios sin presupuesto"
 *     rows={studies}
 *     getRowId={(s) => s.id}
 *     columns={[
 *       { id: 'id', header: 'Estudio', cell: (s) => `N° ${s.id}`, sortValue: (s) => s.id, primary: true },
 *       { id: 'state', header: 'Estado', cell: (s) => <StatusBadge kind="estudio" status={s.state} /> },
 *     ]}
 *     onRowClick={open}
 *     activeRowId={openId}
 *     loading={query.isPending}
 *     error={query.error?.message}
 *     onRetry={query.refetch}
 *     empty={<EmptyState title="No hay estudios" />}
 *   />
 */
export function DataTable<T>(props: DataTableProps<T>) {
  const {
    caption,
    columns,
    rows,
    getRowId,
    onRowClick,
    activeRowId = null,
    selectable = false,
    loading = false,
    loadingRows = 5,
    error = null,
    onRetry,
    empty,
    layout = 'auto',
    maxHeightClass = '',
    densityToggle = false,
  } = props

  const [innerSort, setInnerSort] = useState<SortState>(props.defaultSort ?? null)
  const sort = props.sort !== undefined ? props.sort : innerSort
  const setSort = (next: SortState) => {
    setInnerSort(next)
    props.onSortChange?.(next)
  }

  const [innerDensity, setInnerDensity] = useState<Density>(props.defaultDensity ?? 'comfortable')
  const density = props.density ?? innerDensity
  const setDensity = (next: Density) => {
    setInnerDensity(next)
    props.onDensityChange?.(next)
  }

  const [innerSelected, setInnerSelected] = useState<ReadonlySet<RowId>>(new Set())
  const selected = props.selectedIds ?? innerSelected
  const setSelected = (next: Set<RowId>) => {
    setInnerSelected(next)
    props.onSelectionChange?.(next)
  }

  const wide = useIsWide()
  const asCards = layout === 'cards' || (layout === 'auto' && !wide)

  const sorted = useMemo(() => {
    const column = columns.find((c) => c.id === sort?.id)
    if (!column?.sortValue || !sort) return rows
    const value = column.sortValue
    const factor = sort.direction === 'asc' ? 1 : -1
    // Array.prototype.sort is stable: equal rows keep the order they came in.
    return [...rows].sort((a, b) => factor * compare(value(a), value(b)))
  }, [rows, columns, sort])

  const toggleSort = (column: Column<T>) => {
    if (!column.sortValue) return
    if (sort?.id !== column.id) setSort({ id: column.id, direction: 'asc' })
    else if (sort.direction === 'asc') setSort({ id: column.id, direction: 'desc' })
    else setSort(null)
  }

  const toggleRow = (id: RowId) => {
    const next = new Set(selected)
    if (next.has(id)) next.delete(id)
    else next.add(id)
    setSelected(next)
  }
  const allSelected = sorted.length > 0 && sorted.every((row) => selected.has(getRowId(row)))
  const someSelected = sorted.some((row) => selected.has(getRowId(row)))
  const toggleAll = () => setSelected(allSelected ? new Set() : new Set(sorted.map(getRowId)))

  const selectionName = (row: T) => props.selectionLabel?.(row) ?? 'Seleccionar fila'
  const showEmpty = !loading && !error && sorted.length === 0
  const emptyNode = empty ?? <EmptyState compact title="No hay datos para mostrar" />

  // A click on a link, a button or a field inside a row belongs to it, not to the row.
  const rowClick = (row: T) => (event: MouseEvent<HTMLElement>) => {
    const inner = (event.target as HTMLElement).closest('a, button, input, select, textarea, label')
    if (!inner || inner === event.currentTarget) onRowClick?.(row)
  }
  const rowKey = (row: T) => (event: KeyboardEvent<HTMLElement>) => {
    if (event.target !== event.currentTarget) return
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault()
      onRowClick?.(row)
    }
  }

  const errorBlock = (
    <div role="alert" className="space-y-3 p-4 text-sm text-error">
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

  const toolbar = densityToggle && !asCards && (
    <div className="flex justify-end border-b border-hair px-3 py-2">
      <fieldset className="flex items-center gap-2 text-xs text-muted">
        <legend className="sr-only">Densidad de la tabla</legend>
        <span aria-hidden="true">Densidad</span>
        {(['comfortable', 'compact'] as const).map((value) => (
          <label key={value} className="cursor-pointer">
            <input
              type="radio"
              name={`density-${caption}`}
              checked={density === value}
              onChange={() => setDensity(value)}
              className="peer sr-only"
            />
            <span className="inline-flex min-h-8 items-center rounded-control px-2 text-ink-soft peer-checked:bg-brand-soft peer-checked:font-semibold peer-checked:text-brand-strong peer-focus-visible:outline-2 peer-focus-visible:outline-offset-1 peer-focus-visible:outline-brand">
              {value === 'comfortable' ? 'Cómoda' : 'Compacta'}
            </span>
          </label>
        ))}
      </fieldset>
    </div>
  )

  if (asCards) {
    const primary = columns.find((c) => c.primary) ?? columns[0]
    const sortable = columns.filter((c) => c.sortValue)
    return (
      <div className="space-y-3">
        {sortable.length > 0 && (
          <div className="flex items-center gap-2 text-sm">
            <label htmlFor={`sort-${caption}`} className="text-muted">
              Ordenar por
            </label>
            <select
              id={`sort-${caption}`}
              value={sort?.id ?? ''}
              onChange={(e) =>
                setSort(
                  e.target.value
                    ? { id: e.target.value, direction: sort?.direction ?? 'asc' }
                    : null,
                )
              }
              className="min-h-11 rounded-control border border-line bg-panel px-2 text-ink"
            >
              <option value="">Sin ordenar</option>
              {sortable.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.header}
                </option>
              ))}
            </select>
            {sort && (
              <Button
                variant="secondary"
                aria-label={
                  sort.direction === 'asc'
                    ? 'Orden ascendente, cambiar a descendente'
                    : 'Orden descendente, cambiar a ascendente'
                }
                onClick={() =>
                  setSort({ id: sort.id, direction: sort.direction === 'asc' ? 'desc' : 'asc' })
                }
              >
                <Icon name={sort.direction === 'asc' ? 'chevronUp' : 'chevronDown'} />
              </Button>
            )}
          </div>
        )}
        <section aria-label={caption} aria-busy={loading}>
          {loading ? (
            <SkeletonRows rows={loadingRows} />
          ) : error ? (
            <div className="rounded-card border border-danger-line bg-error-soft">{errorBlock}</div>
          ) : showEmpty ? (
            emptyNode
          ) : (
            <ul className="space-y-2">
              {sorted.map((row) => {
                const id = getRowId(row)
                const active = activeRowId === id
                return (
                  <li
                    key={id}
                    tabIndex={onRowClick ? 0 : undefined}
                    aria-current={active ? 'true' : undefined}
                    onClick={onRowClick ? rowClick(row) : undefined}
                    onKeyDown={onRowClick ? rowKey(row) : undefined}
                    className={`rounded-card border bg-panel p-3 shadow-card ${
                      active ? 'border-brand bg-brand-soft' : 'border-hair'
                    } ${onRowClick ? 'cursor-pointer' : ''}`}
                  >
                    <div className="flex items-start gap-3">
                      {selectable && (
                        <input
                          type="checkbox"
                          aria-label={selectionName(row)}
                          checked={selected.has(id)}
                          onChange={() => toggleRow(id)}
                          className="mt-1 size-5"
                        />
                      )}
                      <div className="min-w-0 flex-1 space-y-2">
                        <div className="font-medium text-ink">{primary.cell(row)}</div>
                        <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm">
                          {columns
                            .filter((c) => c !== primary && !c.hideInCards)
                            .map((c) => (
                              <div key={c.id} className="contents">
                                <dt className="text-muted">{c.header}</dt>
                                <dd className="min-w-0 text-ink">{c.cell(row)}</dd>
                              </div>
                            ))}
                        </dl>
                      </div>
                    </div>
                  </li>
                )
              })}
            </ul>
          )}
        </section>
      </div>
    )
  }

  const pad = density === 'compact' ? 'px-3 py-1.5' : 'px-4 py-3'
  const columnCount = columns.length + (selectable ? 1 : 0)
  return (
    <div className="rounded-card border border-hair bg-panel shadow-card">
      {toolbar}
      <div className={`overflow-auto rounded-card ${maxHeightClass}`}>
        <table aria-busy={loading} className="w-full border-collapse text-left text-sm">
          <caption className="sr-only">{caption}</caption>
          <thead className="sticky top-0 z-10 bg-panel-2">
            <tr>
              {selectable && (
                <th scope="col" className={`w-10 border-b border-hair ${pad}`}>
                  <SelectAll
                    checked={allSelected}
                    indeterminate={someSelected && !allSelected}
                    disabled={sorted.length === 0}
                    onChange={toggleAll}
                  />
                </th>
              )}
              {columns.map((column) => {
                const active = sort?.id === column.id
                const ariaSort = !column.sortValue
                  ? undefined
                  : active
                    ? sort.direction === 'asc'
                      ? 'ascending'
                      : 'descending'
                    : 'none'
                return (
                  <th
                    key={column.id}
                    scope="col"
                    aria-sort={ariaSort}
                    className={`border-b border-hair text-xs font-semibold text-muted ${pad} ${column.align === 'end' ? 'text-right' : ''}`}
                  >
                    {column.sortValue ? (
                      <button
                        type="button"
                        onClick={() => toggleSort(column)}
                        className="-mx-1 inline-flex min-h-8 items-center gap-1 rounded-control px-1 hover:text-ink focus-visible:outline-2 focus-visible:outline-brand"
                      >
                        {column.header}
                        <Icon
                          name={
                            active
                              ? sort.direction === 'asc'
                                ? 'chevronUp'
                                : 'chevronDown'
                              : 'chevronsUpDown'
                          }
                          size={14}
                        />
                      </button>
                    ) : (
                      column.header
                    )}
                  </th>
                )
              })}
            </tr>
          </thead>
          <tbody>
            {loading &&
              Array.from({ length: loadingRows }, (_, i) => (
                <tr key={`loading-${i}`} aria-hidden="true">
                  {Array.from({ length: columnCount }, (_, j) => (
                    <td key={j} className={`border-b border-hair ${pad}`}>
                      <Skeleton className="h-4 w-full" />
                    </td>
                  ))}
                </tr>
              ))}
            {loading && (
              <tr>
                <td colSpan={columnCount} className="sr-only" role="status">
                  Cargando…
                </td>
              </tr>
            )}
            {!loading && error && (
              <tr>
                <td colSpan={columnCount} className="bg-error-soft">
                  {errorBlock}
                </td>
              </tr>
            )}
            {showEmpty && (
              <tr>
                <td colSpan={columnCount} className="p-4">
                  {emptyNode}
                </td>
              </tr>
            )}
            {!loading &&
              !error &&
              sorted.map((row) => {
                const id = getRowId(row)
                const active = activeRowId === id
                return (
                  <tr
                    key={id}
                    tabIndex={onRowClick ? 0 : undefined}
                    aria-current={active ? 'true' : undefined}
                    onClick={onRowClick ? rowClick(row) : undefined}
                    onKeyDown={onRowClick ? rowKey(row) : undefined}
                    className={`border-b border-hair last:border-b-0 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-brand ${
                      active ? 'bg-brand-soft' : onRowClick ? 'hover:bg-panel-2' : ''
                    } ${onRowClick ? 'cursor-pointer' : ''}`}
                  >
                    {selectable && (
                      <td className={pad}>
                        <input
                          type="checkbox"
                          aria-label={selectionName(row)}
                          checked={selected.has(id)}
                          onChange={() => toggleRow(id)}
                          className="size-4"
                        />
                      </td>
                    )}
                    {columns.map((column) => (
                      <td
                        key={column.id}
                        className={`text-ink ${pad} ${column.align === 'end' ? 'text-right tabular-nums' : ''}`}
                      >
                        {column.cell(row)}
                      </td>
                    ))}
                  </tr>
                )
              })}
          </tbody>
        </table>
      </div>
    </div>
  )
}

function SelectAll({
  checked,
  indeterminate,
  disabled,
  onChange,
}: {
  checked: boolean
  indeterminate: boolean
  disabled: boolean
  onChange: () => void
}) {
  const ref = useRef<HTMLInputElement>(null)
  useEffect(() => {
    if (ref.current) ref.current.indeterminate = indeterminate
  }, [indeterminate])
  return (
    <input
      ref={ref}
      type="checkbox"
      aria-label="Seleccionar todas las filas"
      checked={checked}
      disabled={disabled}
      onChange={onChange}
      className="size-4"
    />
  )
}

/** Numbers by value, dates by time, text in Spanish order with numbers inside it in numeric order. Empty goes last. */
function compare(
  a: string | number | Date | null | undefined,
  b: string | number | Date | null | undefined,
): number {
  const empty = (v: unknown) => v === null || v === undefined || v === ''
  if (empty(a) || empty(b)) return empty(a) ? (empty(b) ? 0 : 1) : -1
  const x = a instanceof Date ? a.getTime() : a!
  const y = b instanceof Date ? b.getTime() : b!
  if (typeof x === 'number' && typeof y === 'number') return x - y
  return String(x).localeCompare(String(y), 'es', { numeric: true, sensitivity: 'base' })
}

const WIDE_QUERY = '(min-width: 48rem)'

/** True from the `md` breakpoint up. Without `matchMedia` (tests, old browsers) it is a wide screen. */
function useIsWide(): boolean {
  return useSyncExternalStore(
    (notify) => {
      try {
        const query = window.matchMedia(WIDE_QUERY)
        query.addEventListener('change', notify)
        return () => query.removeEventListener('change', notify)
      } catch {
        return () => {}
      }
    },
    () => {
      try {
        return window.matchMedia(WIDE_QUERY).matches
      } catch {
        return true
      }
    },
    () => true,
  )
}
