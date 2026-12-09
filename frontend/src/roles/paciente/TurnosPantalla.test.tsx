import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { mockApi, renderApp, startTestSession } from '../../test-utils'

const PATH = '/paciente/turnos'
const MIS_TURNOS = 'GET /turnos/mis-turnos'
const CANCELAR = 'POST /turnos/7/cancelar'
const HABILITADOS = 'GET /turnos/habilitados'

const LAB = {
  id: 1,
  nombre: 'Laboratorio de extracción Córdoba 1',
  direccion: 'Av. San Martín 100, Córdoba',
  provincia: 'Córdoba',
  latitud: -31.42,
  longitud: -64.18,
  proximo_turno: null,
}
const TURNO = {
  id: 7,
  estudio_id: 1,
  laboratorio: LAB,
  inicio: '2026-11-03T09:15:00-03:00',
  estado: 'Programado',
  recordatorio_para: '2026-11-02T09:15:00-03:00',
  puede_cancelar: true,
  orden_extraccion_url: '/turnos/7/orden-extraccion',
  consentimiento_url: '/turnos/7/consentimiento-informado',
}

afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
})
beforeEach(() => {
  localStorage.clear()
  startTestSession('paciente')
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-11-01T12:00:00-03:00'))
})

describe('Mis turnos: cancelar', () => {
  it('pide confirmación y cancela un turno futuro', async () => {
    let turnos = [TURNO]
    const mock = mockApi({
      [HABILITADOS]: { body: [] },
      [MIS_TURNOS]: () => ({ body: turnos }),
      [CANCELAR]: () => {
        turnos = [{ ...TURNO, estado: 'Cancelado', puede_cancelar: false }]
        return { body: { turno: turnos[0], estudio_estado: 'Pagado' } }
      },
    })
    renderApp(PATH)
    const user = userEvent.setup()

    await user.click(await screen.findByRole('button', { name: 'Cancelar el turno' }))
    expect(screen.getByText(/No tiene costo/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Sí, cancelar el turno' }))

    expect(await screen.findByRole('status')).toHaveTextContent('Cancelaste el turno, sin costo.')
    expect(await screen.findByText('Cancelado')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Cancelar el turno' })).not.toBeInTheDocument()
    expect(mock).toHaveBeenCalledWith(
      expect.stringContaining('/turnos/7/cancelar'),
      expect.objectContaining({ method: 'POST' }),
    )
  })

  it('se puede arrepentir antes de confirmar', async () => {
    const mock = mockApi({ [HABILITADOS]: { body: [] }, [MIS_TURNOS]: { body: [TURNO] } })
    renderApp(PATH)
    const user = userEvent.setup()

    await user.click(await screen.findByRole('button', { name: 'Cancelar el turno' }))
    await user.click(screen.getByRole('button', { name: 'No, conservarlo' }))

    expect(screen.getByRole('button', { name: 'Cancelar el turno' })).toBeInTheDocument()
    expect(mock.mock.calls.some(([, init]) => init?.method === 'POST')).toBe(false)
  })

  it('un turno que ya pasó lleva la marca «Pasó» y cada turno tiene su fila con el estado', async () => {
    mockApi({
      [HABILITADOS]: { body: [] },
      [MIS_TURNOS]: {
        body: [
          { ...TURNO, id: 8, inicio: '2026-10-01T09:15:00-03:00', puede_cancelar: false },
          TURNO,
        ],
      },
    })
    renderApp(PATH)

    await screen.findAllByText('Programado')
    const filas = screen.getAllByRole('row').slice(1)
    expect(filas).toHaveLength(2)
    expect(screen.getAllByText('Pasó')).toHaveLength(1)
    expect(filas[0]).toHaveTextContent('Pasó')
    expect(filas[1]).not.toHaveTextContent('Pasó')
    expect(filas[1]).toHaveTextContent('Programado')
  })

  it('el estado de cada turno es un distintivo con texto: Programado, Cancelado y Ausente', async () => {
    mockApi({
      [HABILITADOS]: { body: [] },
      [MIS_TURNOS]: {
        body: [
          { ...TURNO, id: 1 },
          { ...TURNO, id: 2, estado: 'Cancelado', puede_cancelar: false },
          { ...TURNO, id: 3, estado: 'Ausente', puede_cancelar: false },
        ],
      },
    })
    renderApp(PATH)

    for (const estado of ['Programado', 'Cancelado', 'Ausente']) {
      expect(await screen.findByText(estado)).toBeInTheDocument()
    }
  })

  it('el diálogo para cancelar empieza con el foco en «No, conservarlo»', async () => {
    mockApi({ [HABILITADOS]: { body: [] }, [MIS_TURNOS]: { body: [TURNO] } })
    renderApp(PATH)
    const user = userEvent.setup()

    await user.click(await screen.findByRole('button', { name: 'Cancelar el turno' }))

    expect(screen.getByRole('button', { name: 'No, conservarlo' })).toHaveFocus()
  })

  it('un turno cuya hora ya pasó no se puede cancelar', async () => {
    mockApi({
      [HABILITADOS]: { body: [] },
      [MIS_TURNOS]: { body: [{ ...TURNO, puede_cancelar: false }] },
    })
    renderApp(PATH)

    expect(await screen.findByText(/El horario de este turno ya pasó/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Cancelar el turno' })).not.toBeInTheDocument()
  })

  it('muestra el error cuando el servidor no deja cancelar', async () => {
    mockApi({
      [HABILITADOS]: { body: [] },
      [MIS_TURNOS]: { body: [TURNO] },
      [CANCELAR]: {
        status: 409,
        body: { detalle: 'El horario del turno ya pasó: no se puede cancelar.' },
      },
    })
    renderApp(PATH)
    const user = userEvent.setup()

    await user.click(await screen.findByRole('button', { name: 'Cancelar el turno' }))
    await user.click(screen.getByRole('button', { name: 'Sí, cancelar el turno' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('ya pasó')
  })

  it('invita a sacar un turno cuando todavía no hay ninguno', async () => {
    mockApi({ [HABILITADOS]: { body: [] }, [MIS_TURNOS]: { body: [] } })
    renderApp(PATH)
    expect(await screen.findByText(/Todavía no sacaste ningún turno/)).toBeInTheDocument()
  })

  it('avisa las inasistencias acumuladas y ofrece reprogramar', async () => {
    mockApi({
      [HABILITADOS]: {
        body: [{ estudio_id: 1, estado: 'TurnoSacado', motivo: 'nueva_reserva', inasistencias: 2 }],
      },
      [MIS_TURNOS]: { body: [{ ...TURNO, estado: 'Ausente', puede_cancelar: false }] },
    })
    renderApp(PATH)

    expect(await screen.findByText(/registramos 2 inasistencias/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Reprogramar el turno' })).toBeInTheDocument()
    expect(screen.queryByText(/límite de 5 inasistencias/)).not.toBeInTheDocument()
  })

  it('al llegar a 5 inasistencias lo informa pero deja reprogramar', async () => {
    mockApi({
      [HABILITADOS]: {
        body: [{ estudio_id: 1, estado: 'TurnoSacado', motivo: 'nueva_reserva', inasistencias: 5 }],
      },
      [MIS_TURNOS]: { body: [] },
    })
    renderApp(PATH)

    expect(await screen.findByText(/Llegaste al límite de 5 inasistencias/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Reprogramar el turno' })).toBeInTheDocument()
  })

  it('muestra el remuestreo pendiente por ADN insuficiente y ofrece un nuevo turno', async () => {
    mockApi({
      [HABILITADOS]: {
        body: [
          {
            estudio_id: 1,
            estado: 'TurnoSacado',
            motivo: 'nueva_reserva',
            inasistencias: 0,
            remuestreo_motivo: 'adn_desnaturalizado',
          },
        ],
      },
      [MIS_TURNOS]: { body: [] },
    })
    renderApp(PATH)

    expect(
      await screen.findByText(
        /hace falta una nueva muestra porque el ADN de la muestra no alcanzó/,
      ),
    ).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Sacar un nuevo turno' })).toBeInTheDocument()
    expect(screen.queryByText(/inasistencia/)).not.toBeInTheDocument()
  })
})
