import { fireEvent, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import { mockApi, renderApp, renderWithQuery, startTestSession } from '../../test-utils'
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

describe('The link back to all the studies', () => {
  it('inside the app it goes to the studies screen and not out of it', async () => {
    startTestSession('paciente')
    mockApi({
      'GET /consulta_medica/my-studies': { body: [STUDY] },
      'GET /avisos/pendientes': { body: { count: 0 } },
    })
    renderApp('/paciente/estudios?study_id=4')

    expect(await screen.findByRole('link', { name: 'Ver todos mis estudios' })).toHaveAttribute(
      'href',
      '/paciente/estudios',
    )
  })
})

describe('The states of the list', () => {
  it('shows the state of each study as a badge with its text', async () => {
    mockApi({ 'GET /consulta_medica/my-studies': { body: [STUDY, SECOND_STUDY] } })
    renderStudies()

    expect(await screen.findByText('Creado')).toBeInTheDocument()
    expect(screen.getByText('Resultado disponible')).toBeInTheDocument()
  })

  it('says it could not load and offers to try again', async () => {
    const mock = mockApi({
      'GET /consulta_medica/my-studies': { status: 500, body: { detail: 'No se pudo cargar.' } },
    })
    renderStudies()

    expect(await screen.findByRole('alert')).toBeInTheDocument()
    const before = mock.mock.calls.length
    fireEvent.click(screen.getByRole('button', { name: 'Reintentar' }))
    await vi.waitFor(() => expect(mock.mock.calls.length).toBeGreaterThan(before))
  })

  it('offers the voucher download only on the study that has one', async () => {
    mockApi({
      'GET /consulta_medica/my-studies': { body: [STUDY, SECOND_STUDY] },
      'GET /facturacion/mis-comprobantes': {
        body: [{ estudio_id: 5, estado: 'Emitida', numero: '0001-00000001' }],
      },
    })
    renderStudies()

    expect(await screen.findAllByRole('button', { name: 'Descargar comprobante' })).toHaveLength(1)
  })
})
