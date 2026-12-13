import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import { mockApi, renderWithQuery } from '../../test-utils'
import EstudiosDisponiblesPantalla from './EstudiosDisponiblesPantalla'

const DISPONIBLE = {
  id: 7,
  state: 'EnElAreaDeBioinformatica',
  pompe_urgent: true,
  secondary_findings: false,
  state_changed_at: '2026-12-01T10:00:00+00:00',
  genes: [{ gene: 'GAA', origin: 'patologia' }],
}
const ASIGNADO = {
  id: 3,
  study_id: 5,
  bioinformatician_id: 'b-1',
  outcome: null,
  started_at: '2026-12-02T10:00:00+00:00',
  finished_at: null,
}

function render() {
  return renderWithQuery(
    <MemoryRouter>
      <EstudiosDisponiblesPantalla />
    </MemoryRouter>,
  )
}

// jsdom has no showModal: the dialog just gets its `open` attribute.
beforeAll(() => {
  HTMLDialogElement.prototype.showModal = function showModal() {
    this.setAttribute('open', '')
  }
})

describe('Estudios disponibles para analizar', () => {
  it('lista los estudios pendientes y los asignados en tablas con su estado', async () => {
    mockApi({
      'GET /bioinformatica/studies/available': { body: [DISPONIBLE] },
      'GET /bioinformatica/analyses': { body: [ASIGNADO] },
    })
    render()

    const pendientes = await screen.findByRole('table', {
      name: 'Estudios pendientes de asignación',
    })
    expect(within(pendientes).getByText('#7')).toBeInTheDocument()
    expect(within(pendientes).getByText('Pompe urgente')).toBeInTheDocument()
    expect(within(pendientes).getByText('GAA')).toBeInTheDocument()
    expect(within(pendientes).getByRole('button', { name: 'Tomar estudio' })).toBeEnabled()

    const asignados = await screen.findByRole('table', { name: 'Mis estudios asignados' })
    expect(within(asignados).getByText('#5')).toBeInTheDocument()
    expect(within(asignados).getByText('En análisis')).toBeInTheDocument()
  })

  it('tomar un estudio pide confirmar la asignación', async () => {
    mockApi({
      'GET /bioinformatica/studies/available': { body: [DISPONIBLE] },
      'GET /bioinformatica/analyses': { body: [] },
    })
    render()

    await userEvent.setup().click(await screen.findByRole('button', { name: 'Tomar estudio' }))

    expect(screen.getByRole('button', { name: 'Confirmar asignación' })).toBeInTheDocument()
  })
})
