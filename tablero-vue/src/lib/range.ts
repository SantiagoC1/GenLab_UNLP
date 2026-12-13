import type { Filters } from './types'

export interface Drill {
  year: string | null
  month: string | null
}

/** Último día del mes `YYYY-MM`, con dos dígitos. */
function lastDayOf(month: string): string {
  const [year, number] = month.split('-').map(Number)
  return String(new Date(year, number, 0).getDate()).padStart(2, '0')
}

/** El nivel que se muestra en el gráfico de tiempo: año, mes o día. */
export function levelOf(drill: Drill): 'year' | 'month' | 'day' {
  if (drill.month) return 'day'
  if (drill.year) return 'month'
  return 'year'
}

/**
 * Las fechas que corresponden al nivel de drill down: todo el año o todo el mes elegido. Se
 * cruzan con las fechas del filtro, así que el drill down nunca muestra días que el filtro excluye.
 */
export function rangeFor(drill: Drill, filters: Filters): { since: string; until: string } {
  let since = ''
  let until = ''
  if (drill.month) {
    since = `${drill.month}-01`
    until = `${drill.month}-${lastDayOf(drill.month)}`
  } else if (drill.year) {
    since = `${drill.year}-01-01`
    until = `${drill.year}-12-31`
  }
  if (filters.since && (!since || filters.since > since)) since = filters.since
  if (filters.until && (!until || filters.until < until)) until = filters.until
  return { since, until }
}
