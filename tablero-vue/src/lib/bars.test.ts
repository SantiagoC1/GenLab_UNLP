import { describe, expect, it } from 'vitest'
import { BAR_METRICS, byValue } from './bars'
import type { Group } from './types'

function group(label: string, changes: Partial<Group>): Group {
  return {
    key: label,
    label,
    studies: 0,
    budget_usd: 0,
    collected_usd: 0,
    coupon_discount_usd: 0,
    avg_days_to_result: null,
    rejection_rate: null,
    resampling_rate: null,
    pompe_urgent: 0,
    avg_genes: null,
    ...changes,
  }
}

describe('byValue', () => {
  it('pone arriba el grupo con el valor más alto', () => {
    const groups = [group('A', { studies: 2 }), group('B', { studies: 5 })]

    expect(byValue(groups, 'studies').map((g) => g.label)).toEqual(['B', 'A'])
  })

  it('saca los grupos sin dato, como un médico sin resultados', () => {
    const groups = [
      group('A', { avg_days_to_result: null }),
      group('B', { avg_days_to_result: 3 }),
      group('C', { avg_days_to_result: 9.5 }),
    ]

    expect(byValue(groups, 'avg_days_to_result').map((g) => g.label)).toEqual(['C', 'B'])
  })

  it('conserva un valor en cero: es un dato y no una falta de dato', () => {
    const groups = [group('A', { rejection_rate: 0 }), group('B', { rejection_rate: null })]

    expect(byValue(groups, 'rejection_rate').map((g) => g.label)).toEqual(['A'])
  })

  it('no cambia el arreglo original', () => {
    const groups = [group('A', { studies: 1 }), group('B', { studies: 2 })]

    byValue(groups, 'studies')

    expect(groups.map((g) => g.label)).toEqual(['A', 'B'])
  })
})

describe('BAR_METRICS', () => {
  it('muestra la tasa como porcentaje y los días con un decimal', () => {
    expect(BAR_METRICS.rejection_rate.format(0.25)).toBe('25%')
    expect(BAR_METRICS.avg_days_to_result.format(12.46)).toBe('12,5')
  })
})
