import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { mockApi, renderWithQuery } from '../../test-utils'
import HistoriaClinicaPantalla from './HistoriaClinicaPantalla'

const PATIENTS = [{ id: 'p-1', name: 'Ana Pérez', dni: '30123456' }]

describe('Historia clínica del médico', () => {
  it('muestra la historia clínica del paciente elegido', async () => {
    mockApi({
      'GET /historia_clinica/patients': { body: PATIENTS },
      'GET /historia_clinica/patients/p-1': {
        body: {
          patient_id: 'p-1',
          patient_name: 'Ana Pérez',
          dni: '30123456',
          birth_date: '2015-03-02',
          clinical_summary: 'Hipotonía desde el mes.',
        },
      },
    })
    renderWithQuery(<HistoriaClinicaPantalla />)

    await screen.findByRole('option', { name: /Ana Pérez/ })
    await userEvent.selectOptions(screen.getByLabelText('Paciente'), 'p-1')

    expect(await screen.findByText('Hipotonía desde el mes.')).toBeInTheDocument()
  })

  it('avisa cuando no hay pacientes para ver', async () => {
    mockApi({ 'GET /historia_clinica/patients': { body: [] } })
    renderWithQuery(<HistoriaClinicaPantalla />)

    expect(await screen.findByText(/Todavía no tenés pacientes/)).toBeInTheDocument()
  })

  it('muestra el error si no tiene autorización', async () => {
    mockApi({
      'GET /historia_clinica/patients': { body: PATIENTS },
      'GET /historia_clinica/patients/p-1': {
        status: 403,
        body: { detalle: 'No tenés autorización para ver esta historia clínica.' },
      },
    })
    renderWithQuery(<HistoriaClinicaPantalla />)

    await screen.findByRole('option', { name: /Ana Pérez/ })
    await userEvent.selectOptions(screen.getByLabelText('Paciente'), 'p-1')

    expect(await screen.findByText(/No tenés autorización/)).toBeInTheDocument()
  })
})
