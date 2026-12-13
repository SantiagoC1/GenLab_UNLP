import { describe, expect, it } from 'vitest'
import { formatDate, formatNumber, formatRate } from './format'
import { filtersQuery } from './query'
import { levelOf, rangeFor } from './range'
import type { Filters } from './types'

const NO_FILTERS: Filters = { since: '', until: '', doctorId: '', pathologyId: '' }

describe('levelOf', () => {
  it('muestra años, luego meses y luego días', () => {
    expect(levelOf({ year: null, month: null })).toBe('year')
    expect(levelOf({ year: '2026', month: null })).toBe('month')
    expect(levelOf({ year: '2026', month: '2026-11' })).toBe('day')
  })
})

describe('rangeFor', () => {
  it('sin drill down ni filtros no limita las fechas', () => {
    expect(rangeFor({ year: null, month: null }, NO_FILTERS)).toEqual({ since: '', until: '' })
  })

  it('un año abarca de enero a diciembre', () => {
    expect(rangeFor({ year: '2026', month: null }, NO_FILTERS)).toEqual({
      since: '2026-01-01',
      until: '2026-12-31',
    })
  })

  it('un mes llega hasta su último día, también en febrero bisiesto', () => {
    expect(rangeFor({ year: '2026', month: '2026-11' }, NO_FILTERS).until).toBe('2026-11-30')
    expect(rangeFor({ year: '2028', month: '2028-02' }, NO_FILTERS).until).toBe('2028-02-29')
  })

  it('se cruza con las fechas del filtro y nunca las agranda', () => {
    const filters = { ...NO_FILTERS, since: '2026-03-15', until: '2026-06-10' }

    expect(rangeFor({ year: '2026', month: null }, filters)).toEqual({
      since: '2026-03-15',
      until: '2026-06-10',
    })
    expect(rangeFor({ year: '2026', month: '2026-04' }, filters)).toEqual({
      since: '2026-04-01',
      until: '2026-04-30',
    })
  })

  it('sin drill down usa las fechas del filtro tal cual', () => {
    const filters = { ...NO_FILTERS, since: '2026-01-05' }

    expect(rangeFor({ year: null, month: null }, filters)).toEqual({
      since: '2026-01-05',
      until: '',
    })
  })
})

describe('filtersQuery', () => {
  it('no manda los filtros vacíos', () => {
    expect(filtersQuery(NO_FILTERS)).toBe('')
  })

  it('traduce cada filtro al nombre que espera la API', () => {
    const filters = { since: '2026-01-01', until: '2026-12-31', doctorId: 'abc', pathologyId: '2' }

    expect(filtersQuery(filters, { agrupar_por: 'month' })).toBe(
      '?desde=2026-01-01&hasta=2026-12-31&medico=abc&patologia=2&agrupar_por=month',
    )
  })
})

describe('format', () => {
  it('un promedio sin datos se muestra como guion', () => {
    expect(formatNumber(null)).toBe('—')
    expect(formatRate(null)).toBe('—')
  })

  it('las fechas no dependen de la zona horaria', () => {
    expect(formatDate('2026-11-01')).toBe('01/11/2026')
  })
})
