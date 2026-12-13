import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { mockApi, sentTo, renderWithQuery } from '../../test-utils'
import HistoriaClinicaPantalla from './HistoriaClinicaPantalla'

const ACCESS = [{ patient_id: 'p-1', patient_name: 'Ana Pérez', doctors: [] }]
const DOCTORS = [
  { id: 'm-2', name: 'Laura Gómez', license_number: 'MP-99' },
  { id: 'm-3', name: 'Pablo Ríos', license_number: null },
]
const RECORD = {
  patient_id: 'p-1',
  patient_name: 'Ana Pérez',
  dni: '30123456',
  birth_date: '2015-03-02',
  clinical_summary: 'Hipotonía desde el mes.',
}

describe('Historia clínica del paciente', () => {
  it('muestra la historia clínica al pedirla', async () => {
    mockApi({
      'GET /historia_clinica/access': { body: ACCESS },
      'GET /historia_clinica/doctors': { body: DOCTORS },
      'GET /historia_clinica/patients/p-1': { body: RECORD },
    })
    renderWithQuery(<HistoriaClinicaPantalla />)

    await userEvent.click(await screen.findByRole('button', { name: 'Ver historia clínica' }))

    expect(await screen.findByText('Hipotonía desde el mes.')).toBeInTheDocument()
  })

  it('pide confirmación antes de autorizar y después lista al médico', async () => {
    const mock = mockApi({
      'GET /historia_clinica/access': { body: ACCESS },
      'GET /historia_clinica/doctors': { body: DOCTORS },
      'POST /historia_clinica/access': {
        status: 201,
        body: [{ ...ACCESS[0], doctors: [{ id: 'm-2', name: 'Laura Gómez' }] }],
      },
    })
    renderWithQuery(<HistoriaClinicaPantalla />)

    await screen.findByRole('option', { name: /Laura Gómez/ })
    await userEvent.selectOptions(screen.getByLabelText('Autorizar a un médico'), 'm-2')
    await userEvent.click(screen.getByRole('button', { name: 'Autorizar' }))

    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText(/no se puede quitar después/)).toBeInTheDocument()
    expect(sentTo(mock, 'POST /historia_clinica/access')).toEqual([])

    await userEvent.click(within(dialog).getByRole('button', { name: 'Autorizar al médico' }))

    expect(await screen.findByRole('listitem')).toHaveTextContent('Laura Gómez')
    expect(sentTo(mock, 'POST /historia_clinica/access')).toEqual([
      { patient_id: 'p-1', doctor_id: 'm-2' },
    ])
    expect(screen.queryByRole('button', { name: /Quitar/ })).not.toBeInTheDocument()
  })

  it('no ofrece a los médicos que ya están autorizados', async () => {
    mockApi({
      'GET /historia_clinica/access': {
        body: [{ ...ACCESS[0], doctors: [{ id: 'm-2', name: 'Laura Gómez' }] }],
      },
      'GET /historia_clinica/doctors': { body: DOCTORS },
    })
    renderWithQuery(<HistoriaClinicaPantalla />)

    await screen.findByRole('option', { name: 'Pablo Ríos' })

    expect(screen.queryByRole('option', { name: /Laura Gómez/ })).not.toBeInTheDocument()
  })
})
