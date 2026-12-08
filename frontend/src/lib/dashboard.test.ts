import { niceMax } from '../components/charts/scale'
import {
  formatDuration,
  formatMonth,
  formatUsd,
  rangeError,
  rangeParams,
  stateLabel,
  toDays,
} from './dashboard'

describe('dashboard formats', () => {
  it('writes durations in days, or in hours under a day', () => {
    expect(formatDuration(2 * 86400)).toBe('2 días')
    expect(formatDuration(129600)).toBe('1,5 días')
    expect(formatDuration(6 * 3600)).toBe('6 h')
    expect(toDays(129600)).toBe(1.5)
  })

  it('writes USD amounts and months in Argentine style', () => {
    expect(formatUsd(1234)).toBe('USD 1.234')
    expect(formatMonth('2026-11')).toBe('nov 26')
    expect(formatMonth('2027-01')).toBe('ene 27')
  })

  it('uses the label of the platform for a state, or the value itself if it is unknown', () => {
    expect(stateLabel('EnViajeACorea')).toBe('En viaje a Corea')
    expect(stateLabel('Otro')).toBe('Otro')
  })

  it('rejects a range that ends before it starts and only that', () => {
    expect(rangeError({ since: '2026-12-01', until: '2026-11-01' })).toMatch(
      /no puede ser posterior/,
    )
    expect(rangeError({ since: '2026-11-01', until: '2026-12-01' })).toBeNull()
    expect(rangeError({ since: '', until: '2026-12-01' })).toBeNull()
    expect(rangeParams({ since: '2026-11-01', until: '' })).toEqual({
      desde: '2026-11-01',
      hasta: '',
    })
  })
})

describe('the scale of the charts', () => {
  it.each([
    [0, 1],
    [3, 5],
    [7, 10],
    [12, 20],
    [231, 250],
    [900, 1000],
  ])('rounds %s up to %s', (value, expected) => {
    expect(niceMax(value)).toBe(expected)
  })
})
