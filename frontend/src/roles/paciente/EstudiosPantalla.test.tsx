import { fireEvent, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import { mockApi, renderWithQuery } from '../../test-utils'
import EstudiosPantalla from './EstudiosPantalla'

const STUDY = {
  id: 4,
  state: 'Creado',
  pompe_urgent: false,
  created_at: '2026-11-20T10:00:00+00:00',
  state_changed_at: '2026-11-20T10:00:00+00:00',
  patient_name: 'Lucía Fernández',
  patient_dni: '30123456',
  pathologies: ['Fabry'],
  gene_count: 1,
}

const SECOND_STUDY = {
  ...STUDY,
  id: 5,
  state: 'ResultadoDisponible',
}

function renderStudies(path = '/paciente/estudios') {
  return renderWithQuery(
    <MemoryRouter initialEntries={[path]}>
      <EstudiosPantalla />
    </MemoryRouter>,
  )
}

describe('Patient studies', () => {
  it('displays the studies belonging to the account', async () => {
    mockApi({
      'GET /consulta_medica/my-studies': {
        body: [STUDY],
      },
    })

    renderStudies()

    expect(await screen.findByText(/Estudio 4/)).toBeInTheDocument()

    expect(screen.queryByText('Pompe urgente')).not.toBeInTheDocument()
  })

  it('displays an empty state when there are no studies', async () => {
    mockApi({
      'GET /consulta_medica/my-studies': {
        body: [],
      },
    })

    renderStudies()

    expect(await screen.findByText('Todavía no tenés estudios.')).toBeInTheDocument()
  })

  it('displays only the study selected from a notification', async () => {
    mockApi({
      'GET /consulta_medica/my-studies': {
        body: [STUDY, SECOND_STUDY],
      },
    })

    renderStudies('/paciente/estudios?study_id=5')

    expect(await screen.findByText(/Estudio 5 ·/)).toBeInTheDocument()

    expect(screen.getByText('Resultado disponible')).toBeInTheDocument()

    expect(screen.queryByText(/Estudio 4 ·/)).not.toBeInTheDocument()
  })

  it('returns to the complete study list', async () => {
    mockApi({
      'GET /consulta_medica/my-studies': {
        body: [STUDY, SECOND_STUDY],
      },
    })

    renderStudies('/paciente/estudios?study_id=5')

    await screen.findByText(/Estudio 5 ·/)

    fireEvent.click(
      screen.getByRole('link', {
        name: 'Ver todos mis estudios',
      }),
    )

    expect(await screen.findByText(/Estudio 4 ·/)).toBeInTheDocument()

    expect(screen.getByText(/Estudio 5 ·/)).toBeInTheDocument()
  })

  it('rejects a study that is not in the patient study list', async () => {
    mockApi({
      'GET /consulta_medica/my-studies': {
        body: [STUDY],
      },
    })

    renderStudies('/paciente/estudios?study_id=999')

    expect(await screen.findByText('El estudio solicitado no está disponible.')).toBeInTheDocument()

    expect(screen.queryByText(/Estudio 4 ·/)).not.toBeInTheDocument()
  })

  it('rejects a requested study when the account has no studies', async () => {
    mockApi({
      'GET /consulta_medica/my-studies': {
        body: [],
      },
    })

    renderStudies('/paciente/estudios?study_id=4')

    expect(await screen.findByText('El estudio solicitado no está disponible.')).toBeInTheDocument()
  })
})
