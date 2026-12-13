import { describe, expect, it } from 'vitest'
import { formatDateTime } from './format'
import { stateLabel } from './states'

describe('formatDateTime', () => {
  it('muestra el instante en hora de Buenos Aires', () => {
    expect(formatDateTime('2026-12-13T20:30:00Z')).toContain('13/12/26')
    expect(formatDateTime('2026-12-13T20:30:00Z')).toContain('17:30')
  })

  it('pasa al día anterior cuando en UTC ya es el siguiente', () => {
    expect(formatDateTime('2026-12-14T01:00:00Z')).toContain('13/12/26')
  })
})

describe('stateLabel', () => {
  it('escribe los estados compuestos con espacios', () => {
    expect(stateLabel('EnViajeACorea')).toBe('En viaje a Corea')
    expect(stateLabel('ResultadoDisponible')).toBe('Resultado disponible')
  })

  it('deja igual los estados de una sola palabra', () => {
    expect(stateLabel('Creado')).toBe('Creado')
  })
})
