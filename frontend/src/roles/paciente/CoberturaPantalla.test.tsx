import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { mockApi, renderApp, sentTo, startTestSession } from '../../test-utils'

const PATH = '/paciente/cobertura'
const ESTUDIOS = 'GET /presupuesto_pago/mis-estudios'
const OBRAS = 'GET /presupuesto_pago/obras-sociales'
const ELEGIR = 'POST /presupuesto_pago/mis-estudios/1/cobertura'

const ESTUDIO = {
  id: 1,
  estado: 'Creado',
  cantidad_genes: 3,
  importe_usd: 500,
  importe_ars: 500000,
  cobertura: null,
}
const LISTA = [
  { id: 'os-osde', nombre: 'OSDE', cobertura: 80 },
  { id: 'os-swiss', nombre: 'Swiss Medical', cobertura: 60 },
]

afterEach(() => vi.unstubAllGlobals())
beforeEach(() => {
  localStorage.clear()
  startTestSession('paciente')
})

describe('Elegir la cobertura por obra social', () => {
  it('muestra el porcentaje de la obra social y deja el estudio a la espera', async () => {
    const mock = mockApi({
      [ESTUDIOS]: { body: [ESTUDIO] },
      [OBRAS]: { body: LISTA },
      [ELEGIR]: { status: 201, body: ESTUDIO },
    })
    renderApp(PATH)
    const user = userEvent.setup()

    expect(await screen.findByText('USD 500')).toBeInTheDocument()
    expect(screen.getByText(/Equivalente en pesos/)).toHaveTextContent('$ 500.000,00')
    await user.selectOptions(await screen.findByLabelText('Obra social'), 'os-osde')
    expect(screen.getByText('80%')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Dejar a la espera de la autorización' }))
    expect(await screen.findByRole('status')).toHaveTextContent('a la espera de la autorización')
    // it sends the id of the module, not the name
    expect(sentTo(mock, ELEGIR)).toEqual([{ obra_social_id: 'os-osde' }])
  })

  it('si la obra social no figura, ofrece solo el pago particular', async () => {
    mockApi({ [ESTUDIOS]: { body: [ESTUDIO] }, [OBRAS]: { body: LISTA } })
    renderApp(PATH)
    const user = userEvent.setup()

    await user.selectOptions(
      await screen.findByLabelText('Obra social'),
      'Mi obra social no figura en la lista',
    )
    expect(screen.getByText(/solo podés pagar de forma particular/)).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: 'Dejar a la espera de la autorización' }),
    ).toBeDisabled()
  })

  it('el enlace al pago particular es absoluto y no vuelve al inicio', async () => {
    mockApi({ [ESTUDIOS]: { body: [ESTUDIO] }, [OBRAS]: { body: LISTA } })
    renderApp(PATH)
    const user = userEvent.setup()

    await user.selectOptions(
      await screen.findByLabelText('Obra social'),
      'Mi obra social no figura en la lista',
    )

    expect(screen.getByRole('link', { name: 'Ir al pago particular' })).toHaveAttribute(
      'href',
      '/paciente/pago',
    )
  })

  it('muestra el error que devuelve el servidor', async () => {
    mockApi({
      [ESTUDIOS]: { body: [ESTUDIO] },
      [OBRAS]: { body: LISTA },
      [ELEGIR]: { status: 409, body: { detalle: 'Ya elegiste una cobertura para este estudio.' } },
    })
    renderApp(PATH)
    const user = userEvent.setup()

    await user.selectOptions(await screen.findByLabelText('Obra social'), 'os-osde')
    await user.click(screen.getByRole('button', { name: 'Dejar a la espera de la autorización' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Ya elegiste una cobertura')
  })

  it('hides the form and offers a retry when the obras sociales module is down', async () => {
    let up = false
    mockApi({
      [ESTUDIOS]: { body: [ESTUDIO] },
      [OBRAS]: () =>
        up
          ? { body: LISTA }
          : {
              status: 503,
              body: { detalle: "El módulo externo 'obras_sociales' no está disponible." },
            },
    })
    renderApp(PATH)
    const user = userEvent.setup()

    const error = await screen.findByRole('alert')
    expect(error).toHaveTextContent(
      'El módulo de obras sociales no está disponible en este momento. Probá de nuevo en unos minutos; no se cambió nada.',
    )
    expect(error).not.toHaveTextContent('obras_sociales')
    expect(screen.queryByLabelText('Obra social')).not.toBeInTheDocument()
    expect(
      screen.queryByRole('button', { name: 'Dejar a la espera de la autorización' }),
    ).not.toBeInTheDocument()

    up = true
    await user.click(screen.getByRole('button', { name: 'Reintentar' }))
    expect(await screen.findByLabelText('Obra social')).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('hides the form and offers a retry when the studies cannot be loaded', async () => {
    mockApi({
      [ESTUDIOS]: { status: 500, body: { detalle: 'Error interno.' } },
      [OBRAS]: { body: LISTA },
    })
    renderApp(PATH)

    expect(await screen.findByRole('alert')).toHaveTextContent('Error interno.')
    expect(screen.getByRole('button', { name: 'Reintentar' })).toBeEnabled()
    expect(screen.queryByLabelText('Obra social')).not.toBeInTheDocument()
  })
})
