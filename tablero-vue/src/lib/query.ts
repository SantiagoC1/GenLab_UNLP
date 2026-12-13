import type { Filters } from './types'

/** La cadena de consulta de los filtros; los vacíos no se mandan. */
export function filtersQuery(filters: Filters, extra: Record<string, string> = {}): string {
  const params = new URLSearchParams()
  if (filters.since) params.set('desde', filters.since)
  if (filters.until) params.set('hasta', filters.until)
  if (filters.doctorId) params.set('medico', filters.doctorId)
  if (filters.pathologyId) params.set('patologia', filters.pathologyId)
  for (const [name, value] of Object.entries(extra)) params.set(name, value)
  const text = params.toString()
  return text ? `?${text}` : ''
}
