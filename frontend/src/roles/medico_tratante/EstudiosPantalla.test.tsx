import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { mockApi, renderWithQuery } from '../../test-utils'
import EstudiosPantalla from './EstudiosPantalla'

const STUDY = {
  id: 7,
  state: 'TurnoSacado',
  pompe_urgent: true,
  created_at: '2026-11-20T10:00:00+00:00',
  state_changed_at: '2026-11-20T10:00:00+00:00',
  patient_name: 'Lucía Fernández',
  patient_dni: '30123456',
  pathologies: ['Pompe', 'Fabry'],
  gene_count: 3,
}

describe('Mis estudios del médico', () => {
  it('muestra cada estudio con su paciente, estado y marca de Pompe urgente', async () => {
    mockApi({ 'GET /consulta_medica/studies': { body: [STUDY] } })
    renderWithQuery(<EstudiosPantalla />)

    expect(await screen.findByText(/Lucía Fernández/)).toBeInTheDocument()
    expect(screen.getByText('Turno sacado')).toBeInTheDocument()
    expect(screen.getByText('Pompe urgente')).toBeInTheDocument()
    expect(screen.getByText('Pompe, Fabry')).toBeInTheDocument()
  })

  it('avisa cuando todavía no hay estudios', async () => {
    mockApi({ 'GET /consulta_medica/studies': { body: [] } })
    renderWithQuery(<EstudiosPantalla />)

    expect(await screen.findByText('Todavía no pediste ningún estudio.')).toBeInTheDocument()
  })

  it('muestra el historial de estados con su fecha y quién lo hizo', async () => {
    mockApi({
      'GET /consulta_medica/studies': { body: [STUDY] },
      'GET /consulta_medica/studies/7/history': {
        body: [
          {
            id: 1,
            from_state: null,
            to_state: 'Creado',
            changed_at: '2026-11-20T10:00:00+00:00',
            changed_by_name: 'Ana Gómez',
            seconds_since_previous: null,
          },
          {
            id: 2,
            from_state: 'Creado',
            to_state: 'Pagado',
            changed_at: '2026-11-21T12:00:00+00:00',
            changed_by_name: null,
            seconds_since_previous: 97200,
          },
        ],
      },
    })
    renderWithQuery(<EstudiosPantalla />)

    await userEvent.setup().click(await screen.findByRole('button', { name: 'Ver historial' }))

    const history = await screen.findByRole('list', { name: 'Historial del estudio 7' })
    expect(history).toHaveTextContent('Creado')
    expect(history).toHaveTextContent('Ana Gómez')
    expect(history).toHaveTextContent('Pagado')
    expect(history).toHaveTextContent('Duración del estado anterior: 1 d 3 h')
    expect(history).toHaveTextContent('Estado actual')
    expect(screen.getByRole('button', { name: 'Ocultar historial' })).toBeInTheDocument()
  })
})
