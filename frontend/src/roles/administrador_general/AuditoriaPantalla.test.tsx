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
})
