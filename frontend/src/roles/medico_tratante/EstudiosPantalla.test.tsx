import { fireEvent, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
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

const SECOND_STUDY = {
  ...STUDY,
  id: 8,
  pompe_urgent: false,
  state: 'Autorizado',
  pathologies: ['Fabry'],
  gene_count: 1,
}

function renderStudies(path = '/medico_tratante/estudios') {
  return renderWithQuery(
    <MemoryRouter initialEntries={[path]}>
      <EstudiosPantalla />
    </MemoryRouter>,
  )
}

describe('Doctor studies', () => {
  it('displays each study with its patient, state and urgent Pompe indicator', async () => {
    mockApi({
      'GET /consulta_medica/studies': {
        body: [STUDY],
      },
    })

    renderStudies()

    expect(await screen.findByText(/Lucía Fernández/)).toBeInTheDocument()

    expect(screen.getByText('Turno sacado')).toBeInTheDocument()

    expect(screen.getByText('Pompe urgente')).toBeInTheDocument()

    expect(screen.getByText('Pompe, Fabry')).toBeInTheDocument()
  })

  it('displays an empty state when there are no studies', async () => {
    mockApi({
      'GET /consulta_medica/studies': {
        body: [],
      },
    })

    renderStudies()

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
    renderStudies()

    await userEvent.setup().click(await screen.findByRole('button', { name: 'Ver historial' }))

    const history = await screen.findByRole('list', { name: 'Historial del estudio 7' })
    expect(history).toHaveTextContent('Creado')
    expect(history).toHaveTextContent('Ana Gómez')
    expect(history).toHaveTextContent('Pagado')
    expect(history).toHaveTextContent('Duración del estado anterior: 1 d 3 h')
    expect(history).toHaveTextContent('Estado actual')
    expect(screen.getByRole('button', { name: 'Ocultar historial' })).toBeInTheDocument()
  })

  it('displays only the study selected from a notification', async () => {
    mockApi({
      'GET /consulta_medica/studies': {
        body: [STUDY, SECOND_STUDY],
      },
    })

    renderStudies('/medico_tratante/estudios?study_id=7')

    expect(await screen.findByText(/Estudio 7 ·/)).toBeInTheDocument()

    expect(screen.queryByText(/Estudio 8 ·/)).not.toBeInTheDocument()

    expect(
      screen.getByRole('link', {
        name: 'Ver todos mis estudios',
      }),
    ).toBeInTheDocument()
  })

  it('returns to the complete study list', async () => {
    mockApi({
      'GET /consulta_medica/studies': {
        body: [STUDY, SECOND_STUDY],
      },
    })

    renderStudies('/medico_tratante/estudios?study_id=7')

    await screen.findByText(/Estudio 7 ·/)

    fireEvent.click(
      screen.getByRole('link', {
        name: 'Ver todos mis estudios',
      }),
    )

    expect(await screen.findByText(/Estudio 8 ·/)).toBeInTheDocument()

    expect(screen.getByText(/Estudio 7 ·/)).toBeInTheDocument()
  })

  it('rejects a study that is not in the doctor study list', async () => {
    mockApi({
      'GET /consulta_medica/studies': {
        body: [STUDY],
      },
    })

    renderStudies('/medico_tratante/estudios?study_id=999')

    expect(await screen.findByText('El estudio solicitado no está disponible.')).toBeInTheDocument()

    expect(screen.queryByText(/Estudio 7 ·/)).not.toBeInTheDocument()
  })

  it('rejects an invalid study identifier', async () => {
    mockApi({
      'GET /consulta_medica/studies': {
        body: [STUDY],
      },
    })

    renderStudies('/medico_tratante/estudios?study_id=invalid')

    expect(await screen.findByText('El estudio solicitado no está disponible.')).toBeInTheDocument()
  })
})
