import { formatNumber, formatRate, formatUsd } from './format'
import type { Group } from './types'

export type BarMetric = 'studies' | 'budget_usd' | 'avg_days_to_result' | 'rejection_rate'

export const BAR_METRICS: Record<BarMetric, { label: string; format: (v: number) => string }> = {
  studies: { label: 'Estudios', format: (value) => String(value) },
  budget_usd: { label: 'Presupuestado (USD)', format: formatUsd },
  avg_days_to_result: { label: 'Días de solicitud a resultado', format: formatNumber },
  rejection_rate: { label: 'Tasa de rechazo', format: formatRate },
}

/**
 * Ordena los grupos del valor más alto al más bajo y saca los que no tienen dato (un médico sin
 * resultados no tiene promedio de días), para que la barra más larga quede arriba.
 */
export function byValue(groups: Group[], metric: BarMetric): Group[] {
  return groups
    .filter((group) => group[metric] !== null)
    .sort((a, b) => (b[metric] as number) - (a[metric] as number))
}
