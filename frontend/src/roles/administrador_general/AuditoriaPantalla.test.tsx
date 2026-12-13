import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { mockApi, queriesTo, renderWithQuery } from '../../test-utils'
import AuditoriaPantalla from './AuditoriaPantalla'

const ENTRIES = [
  {
    id: 2,
    entity: 'familiares',
    entity_id: 'p-1',
    action: 'modificacion',
    changed_at: '2026-12-02T10:00:00+00:00',
    changed_by_name: 'Mario López',
    details: {
      paciente: 'Ana Pérez',
      agregados: ['Carolina Ruiz'],
      quitados: ['Mario Ruiz'],
      modificados: [],
    },
  },
  {
    id: 1,
    entity: 'paciente',
    entity_id: 'p-1',
    action: 'alta',
    changed_at: '2026-12-01T10:00:00+00:00',
    changed_by_name: 'Mario López',
    details: { dni: '30123456', nombre: 'Ana Pérez' },
  },
]

describe('Auditoría', () => {
  it('muestra cada modificación con la fecha, el usuario y lo que cambió', async () => {
    mockApi({ 'GET /auditoria': { body: ENTRIES } })
    renderWithQuery(<AuditoriaPantalla />)

    expect(await screen.findByText('Ana Pérez · DNI 30123456')).toBeInTheDocument()
    expect(
      screen.getByText('Paciente Ana Pérez · Agregó: Carolina Ruiz · Quitó: Mario Ruiz'),
    ).toBeInTheDocument()
    expect(screen.getAllByText('Mario López')).toHaveLength(2)
    expect(screen.getByText('Modificación')).toBeInTheDocument()
  })

  it('filtra por tipo de entidad', async () => {
    const mock = mockApi({ 'GET /auditoria': { body: ENTRIES } })
    renderWithQuery(<AuditoriaPantalla />)
    await screen.findByText('Ana Pérez · DNI 30123456')

    await userEvent.setup().selectOptions(screen.getByLabelText('Tipo'), 'familiares')

    await screen.findByText('Ana Pérez · DNI 30123456')
    expect(queriesTo(mock, 'GET /auditoria').map((q) => q.get('entity'))).toContain('familiares')
  })

  it('avisa cuando no hay modificaciones', async () => {
    mockApi({ 'GET /auditoria': { body: [] } })
    renderWithQuery(<AuditoriaPantalla />)

    expect(await screen.findByText('Todavía no hay modificaciones.')).toBeInTheDocument()
  })

  it('describe las modificaciones de un estudio sin datos del paciente', async () => {
    mockApi({
      'GET /auditoria': {
        body: [
          {
            id: 5,
            entity: 'estudio',
            entity_id: '7',
            action: 'alta',
            changed_at: '2026-12-03T10:00:00+00:00',
            changed_by_name: 'Lucía Fernández',
            details: { cambio: 'pago', payment_id: '1001', importe: '1000.00', moneda: 'ARS' },
          },
          {
            id: 4,
            entity: 'estudio',
            entity_id: '7',
            action: 'autorizacion',
            changed_at: '2026-12-03T09:00:00+00:00',
            changed_by_name: 'Mario López',
            details: { cambio: 'autorizacion', resultado: 'Autorizado', porcentaje: 80 },
          },
        ],
      },
    })
    renderWithQuery(<AuditoriaPantalla />)

    expect(
      await screen.findByText('Estudio #7 · Pago confirmado · Pago 1001 · 1000.00 ARS'),
    ).toBeInTheDocument()
    expect(
      screen.getByText(
        'Estudio #7 · Respuesta de la obra social · Resultado Autorizado · Cobertura 80%',
      ),
    ).toBeInTheDocument()
    expect(screen.getAllByText('Estudio')).toHaveLength(3) // the option and two rows
    expect(screen.getByText('Autorización')).toBeInTheDocument()
  })

  it('muestra una entidad desconocida con sus valores simples', async () => {
    mockApi({
      'GET /auditoria': {
        body: [
          {
            id: 6,
            entity: 'muestra',
            entity_id: '3',
            action: 'modificacion',
            changed_at: '2026-12-03T10:00:00+00:00',
            changed_by_name: null,
            details: { operation: 'study_detached_for_resampling', study_id: 7, nested: { a: 1 } },
          },
        ],
      },
    })
    renderWithQuery(<AuditoriaPantalla />)

    expect(
      await screen.findByText('operation: study_detached_for_resampling · study id: 7'),
    ).toBeInTheDocument()
  })

  it('describe los cambios de un lote con palabras', async () => {
    mockApi({
      'GET /auditoria': {
        body: [
          {
            id: 7,
            entity: 'lote',
            entity_id: '3',
            action: 'autorizacion',
            changed_at: '2026-12-03T10:00:00+00:00',
            changed_by_name: 'Laura Gómez',
            details: { cambio: 'autorizacion_ministerio' },
          },
          {
            id: 8,
            entity: 'lote',
            entity_id: '3',
            action: 'modificacion',
            changed_at: '2026-12-03T11:00:00+00:00',
            changed_by_name: null,
            details: { operation: 'study_detached_for_resampling', study_id: 7 },
          },
        ],
      },
    })
    renderWithQuery(<AuditoriaPantalla />)

    expect(await screen.findByText('Lote #3 · Autorizado por el Ministerio')).toBeInTheDocument()
    expect(
      screen.getByText('Lote #3 · Estudio sacado del lote por un remuestreo · Estudio #7'),
    ).toBeInTheDocument()
  })

  it('filtra por el número de la entidad', async () => {
    const mock = mockApi({ 'GET /auditoria': { body: ENTRIES } })
    renderWithQuery(<AuditoriaPantalla />)
    await screen.findByText('Ana Pérez · DNI 30123456')
    const user = userEvent.setup()

    await user.selectOptions(screen.getByLabelText('Tipo'), 'estudio')
    await user.type(screen.getByLabelText('Número'), '7')

    await screen.findByText('Ana Pérez · DNI 30123456')
    const last = queriesTo(mock, 'GET /auditoria').at(-1)
    expect(last?.get('entity')).toBe('estudio')
    expect(last?.get('entity_id')).toBe('7')
  })
})
