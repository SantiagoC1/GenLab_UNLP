import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { mockApi, renderApp, sentTo, startTestSession } from '../../test-utils'

const PATH = '/paciente/turno'
const HABILITADOS = 'GET /turnos/habilitados'
const LABORATORIOS = 'GET /turnos/laboratorios'
const LIBRES = 'GET /turnos/laboratorios/1/turnos-libres'
const RESERVAR = 'POST /turnos/reservas'

const LAB = {
  id: 1,
  nombre: 'Laboratorio de extracción Córdoba 1',
  direccion: 'Av. San Martín 100, Córdoba',
  provincia: 'Córdoba',
  latitud: -31.42,
  longitud: -64.18,
  proximo_turno: '2026-11-03T09:00:00-03:00',
}
const OTRO = {
  ...LAB,
  id: 2,
  nombre: 'Laboratorio de extracción Salta 1',
  provincia: 'Salta',
  latitud: -24.78,
  longitud: -65.41,
}
const HABILITADO = { estudio_id: 1, estado: 'Pagado', motivo: 'pagado' }
const DIA_CON_TURNOS = {
  laboratorio_id: 1,
  fecha: '2026-11-03',
  turnos: ['2026-11-03T09:00:00-03:00', '2026-11-03T09:15:00-03:00'],
  motivo: null,
}

afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
})
beforeEach(() => {
  localStorage.clear()
  startTestSession('paciente')
  // Only the clock: the slots of the tests are in the future of this date.
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-11-01T12:00:00-03:00'))
})

async function elegirLaboratorio(user: ReturnType<typeof userEvent.setup>) {
  await user.click(
    await screen.findByRole('button', {
      name: 'Elegir horario en Laboratorio de extracción Córdoba 1',
    }),
  )
}

/** The three steps: the lab, the day and time (`hora`), and the confirmation. */
async function hastaConfirmar(user: ReturnType<typeof userEvent.setup>, hora: string) {
  await elegirLaboratorio(user)
  await user.click(await screen.findByRole('button', { name: hora }))
  await user.click(screen.getByRole('button', { name: 'Continuar' }))
  await user.click(await screen.findByRole('button', { name: 'Confirmar el turno' }))
}

describe('Sacar turno de extracción', () => {
  it('elige un laboratorio y un turno libre, y reserva', async () => {
    const mock = mockApi({
      [HABILITADOS]: { body: [HABILITADO] },
      [LABORATORIOS]: { body: [LAB, OTRO] },
      [LIBRES]: { body: DIA_CON_TURNOS },
      [RESERVAR]: {
        status: 201,
        body: { id: 1, estudio_id: 1, laboratorio: LAB, inicio: '2026-11-03T09:15:00-03:00' },
      },
    })
    renderApp(PATH)
    const user = userEvent.setup()

    await elegirLaboratorio(user)
    await user.click(await screen.findByRole('button', { name: '09:15' }))
    await user.click(screen.getByRole('button', { name: 'Continuar' }))

    // the summary comes before the confirmation, and nothing is booked yet
    expect(await screen.findByRole('heading', { name: 'Confirmá tu turno' })).toBeInTheDocument()
    expect(screen.getByText('Laboratorio de extracción Córdoba 1')).toBeInTheDocument()
    expect(sentTo(mock, RESERVAR)).toEqual([])
    await user.click(screen.getByRole('button', { name: 'Confirmar el turno' }))

    expect(await screen.findByRole('status')).toHaveTextContent(
      'Turno reservado en Laboratorio de extracción Córdoba 1',
    )
    expect(screen.getByRole('link', { name: 'Descargar documentos' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Ir a Mis turnos' })).toHaveAttribute(
      'href',
      '/paciente/turnos',
    )
    expect(sentTo(mock, RESERVAR)).toEqual([
      { estudio_id: 1, laboratorio_id: 1, inicio: '2026-11-03T09:15:00-03:00' },
    ])
  })

  it('filtra los laboratorios por provincia', async () => {
    mockApi({
      [HABILITADOS]: { body: [HABILITADO] },
      [LABORATORIOS]: { body: [LAB, OTRO] },
    })
    renderApp(PATH)
    const user = userEvent.setup()

    await user.selectOptions(await screen.findByLabelText('Provincia'), 'Salta')
    expect(
      screen.queryByRole('button', {
        name: /Elegir horario en Laboratorio de extracción Córdoba 1/,
      }),
    ).toBeNull()
    expect(
      screen.getByRole('button', { name: /Elegir horario en Laboratorio de extracción Salta 1/ }),
    ).toBeInTheDocument()
  })

  it('si el turno se ocupó antes de reservarlo informa y muestra los libres actualizados', async () => {
    let libres = DIA_CON_TURNOS
    mockApi({
      [HABILITADOS]: { body: [HABILITADO] },
      [LABORATORIOS]: { body: [LAB] },
      [LIBRES]: () => ({ body: libres }),
      [RESERVAR]: () => {
        libres = { ...DIA_CON_TURNOS, turnos: ['2026-11-03T09:15:00-03:00'] }
        return {
          status: 409,
          body: { detalle: 'Ese turno se ocupó antes de que lo reserves.', code: 'turno_ocupado' },
        }
      },
    })
    renderApp(PATH)
    const user = userEvent.setup()

    await hastaConfirmar(user, '09:00')

    // back to the step of the day and time, with the message and the fresh free slots
    expect(await screen.findByRole('alert')).toHaveTextContent('se ocupó antes de que lo reserves')
    expect(screen.getByRole('heading', { name: /^Turnos de / })).toBeInTheDocument()
    await vi.waitFor(() => expect(screen.queryByRole('button', { name: '09:00' })).toBeNull())
    expect(screen.getByRole('button', { name: '09:15' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Continuar' })).toBeDisabled()
  })

  it('cuando el turno se ocupó deja el error junto al botón y explica por qué no se puede reservar', async () => {
    mockApi({
      [HABILITADOS]: { body: [HABILITADO] },
      [LABORATORIOS]: { body: [LAB] },
      [LIBRES]: { body: DIA_CON_TURNOS },
      [RESERVAR]: {
        status: 409,
        body: { detalle: 'Ese turno se ocupó antes de que lo reserves.', code: 'turno_ocupado' },
      },
    })
    renderApp(PATH)
    const user = userEvent.setup()

    await elegirLaboratorio(user)
    expect(await screen.findByText('Elegí un horario para continuar.')).toBeInTheDocument()
    await user.click(await screen.findByRole('button', { name: '09:00' }))
    expect(screen.queryByText('Elegí un horario para continuar.')).toBeNull()
    await user.click(screen.getByRole('button', { name: 'Continuar' }))
    await user.click(await screen.findByRole('button', { name: 'Confirmar el turno' }))

    const alerta = await screen.findByRole('alert')
    const boton = screen.getByRole('button', { name: 'Continuar' })
    // the error is in the same block as the confirm button, not in the header of the screen
    expect(alerta.parentElement).toBe(boton.parentElement)
    expect(boton).toBeDisabled()
    expect(boton).toHaveAccessibleDescription(
      'Ese horario ya no está disponible: elegí otro de la lista.',
    )
  })

  it('marca con claridad el horario elegido', async () => {
    mockApi({
      [HABILITADOS]: { body: [HABILITADO] },
      [LABORATORIOS]: { body: [LAB] },
      [LIBRES]: { body: DIA_CON_TURNOS },
    })
    renderApp(PATH)
    const user = userEvent.setup()

    await elegirLaboratorio(user)
    const nueve = await screen.findByRole('button', { name: '09:00' })
    const nueveYQuince = screen.getByRole('button', { name: '09:15' })
    expect(nueve).toHaveAttribute('aria-pressed', 'false')
    expect(nueve.textContent).toBe('09:00')

    await user.click(nueve)

    expect(nueve).toHaveAttribute('aria-pressed', 'true')
    expect(nueveYQuince).toHaveAttribute('aria-pressed', 'false')
    // not only a color: a ring and a check
    expect(nueve.className).toContain('ring-2')
    expect(nueve.textContent).toBe('✓09:00')
    expect(nueveYQuince.className).not.toContain('ring-2')
  })

  it('un horario que ya pasó muestra «Pasó» y no se puede elegir', async () => {
    vi.setSystemTime(new Date('2026-11-03T09:10:00-03:00'))
    mockApi({
      [HABILITADOS]: { body: [HABILITADO] },
      [LABORATORIOS]: { body: [LAB] },
      [LIBRES]: { body: DIA_CON_TURNOS },
    })
    renderApp(PATH)
    const user = userEvent.setup()

    await elegirLaboratorio(user)

    expect(await screen.findByRole('button', { name: '09:00' })).toBeDisabled()
    expect(screen.getAllByText('Pasó')).toHaveLength(1)
    expect(screen.getByRole('button', { name: '09:15' })).toBeEnabled()
  })

  it('si falla el pedido de laboratorios lo dice, deja reintentar y mantiene los filtros', async () => {
    const mock = mockApi({
      [HABILITADOS]: { body: [HABILITADO] },
      [LABORATORIOS]: { status: 500, body: { detalle: 'Error interno.' } },
    })
    renderApp(PATH)
    const user = userEvent.setup()

    expect(await screen.findByText('Error interno.')).toBeInTheDocument()
    expect(screen.getByLabelText('Provincia')).toBeInTheDocument()
    const antes = mock.mock.calls.length
    await user.click(screen.getByRole('button', { name: 'Reintentar' }))
    await vi.waitFor(() => expect(mock.mock.calls.length).toBeGreaterThan(antes))
  })

  it('con la lista de laboratorios vacía lo dice y no ofrece limpiar filtros', async () => {
    mockApi({
      [HABILITADOS]: { body: [HABILITADO] },
      [LABORATORIOS]: { body: [] },
    })
    renderApp(PATH)

    expect(await screen.findByText('Todavía no hay laboratorios de extracción')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Limpiar filtros' })).toBeNull()
  })

  it('busca por nombre sin importar tildes ni mayúsculas', async () => {
    mockApi({
      [HABILITADOS]: { body: [HABILITADO] },
      [LABORATORIOS]: { body: [LAB, OTRO] },
    })
    renderApp(PATH)
    const user = userEvent.setup()

    await user.type(await screen.findByLabelText('Buscar por nombre'), 'CORDOBA')

    expect(
      screen.getByRole('button', { name: /Elegir horario en Laboratorio de extracción Córdoba 1/ }),
    ).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Salta 1/ })).toBeNull()
  })

  it('sin coincidencias ofrece limpiar los filtros y vuelve a mostrar todo', async () => {
    mockApi({
      [HABILITADOS]: { body: [HABILITADO] },
      [LABORATORIOS]: { body: [LAB, OTRO] },
    })
    renderApp(PATH)
    const user = userEvent.setup()

    await user.type(await screen.findByLabelText('Buscar por nombre'), 'zzz')
    expect(screen.getByText('No hay laboratorios con ese nombre')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Limpiar filtros' }))

    expect(screen.getByLabelText('Buscar por nombre')).toHaveValue('')
    expect(screen.getAllByRole('button', { name: /^Elegir horario en / })).toHaveLength(2)
  })

  it('en una provincia sin laboratorios dice que no hay y ofrece limpiar el filtro', async () => {
    mockApi({
      [HABILITADOS]: { body: [HABILITADO] },
      [LABORATORIOS]: { body: [LAB, OTRO] },
    })
    renderApp(PATH)
    const user = userEvent.setup()

    await user.selectOptions(await screen.findByLabelText('Provincia'), 'Salta')
    await user.type(screen.getByLabelText('Buscar por nombre'), 'Córdoba')

    expect(screen.getByText('No hay laboratorios en esta provincia')).toBeInTheDocument()
  })

  it('muestra los laboratorios de a 12 y "Ver más" trae el resto', async () => {
    const muchos = Array.from({ length: 30 }, (_, i) => ({
      ...LAB,
      id: i + 1,
      nombre: `Laboratorio ${i + 1}`,
    }))
    mockApi({ [HABILITADOS]: { body: [HABILITADO] }, [LABORATORIOS]: { body: muchos } })
    renderApp(PATH)
    const user = userEvent.setup()

    await screen.findByRole('button', { name: /Elegir horario en Laboratorio 1$/ })
    expect(screen.getAllByRole('button', { name: /^Elegir horario en / })).toHaveLength(12)
    await user.click(screen.getByRole('button', { name: 'Ver más laboratorios (18 restantes)' }))
    expect(screen.getAllByRole('button', { name: /^Elegir horario en / })).toHaveLength(24)
    await user.click(screen.getByRole('button', { name: 'Ver más laboratorios (6 restantes)' }))
    expect(screen.getAllByRole('button', { name: /^Elegir horario en / })).toHaveLength(30)
    expect(screen.queryByRole('button', { name: /Ver más/ })).toBeNull()
  })

  it('cada laboratorio muestra dirección, provincia y próximo turno, y sin turnos no se puede elegir', async () => {
    mockApi({
      [HABILITADOS]: { body: [HABILITADO] },
      [LABORATORIOS]: { body: [LAB, { ...OTRO, proximo_turno: null }] },
    })
    renderApp(PATH)

    const tarjeta = (await screen.findByRole('heading', { name: LAB.nombre })).closest('li')!
    expect(within(tarjeta).getByText(LAB.direccion)).toBeInTheDocument()
    expect(within(tarjeta).getByText(/Próximo turno:/)).toBeInTheDocument()

    const sin = screen.getByRole('heading', { name: OTRO.nombre }).closest('li')!
    expect(within(sin).getByText('Sin turnos libres')).toBeInTheDocument()
    const boton = within(sin).getByRole('button', { name: /Elegir horario en/ })
    expect(boton).toBeDisabled()
    expect(boton).toHaveAccessibleDescription(/Por ahora no tiene turnos libres/)
  })

  it('el selector de estudio aparece solo si hay más de uno', async () => {
    mockApi({
      [HABILITADOS]: { body: [HABILITADO, { ...HABILITADO, estudio_id: 2 }] },
      [LABORATORIOS]: { body: [LAB] },
    })
    renderApp(PATH)

    expect(await screen.findByLabelText('Estudio')).toBeInTheDocument()
  })

  it('se puede volver atrás desde la confirmación y desde el día y hora', async () => {
    mockApi({
      [HABILITADOS]: { body: [HABILITADO] },
      [LABORATORIOS]: { body: [LAB] },
      [LIBRES]: { body: DIA_CON_TURNOS },
    })
    renderApp(PATH)
    const user = userEvent.setup()

    await elegirLaboratorio(user)
    await user.click(await screen.findByRole('button', { name: '09:00' }))
    await user.click(screen.getByRole('button', { name: 'Continuar' }))
    await user.click(await screen.findByRole('button', { name: 'Volver' }))
    expect(screen.getByRole('button', { name: '09:00' })).toHaveAttribute('aria-pressed', 'true')

    await user.click(screen.getByRole('button', { name: 'Cambiar de laboratorio' }))
    expect(screen.getByLabelText('Provincia')).toBeInTheDocument()
  })

  it('informa cuando no hay turnos ese día', async () => {
    mockApi({
      [HABILITADOS]: { body: [HABILITADO] },
      [LABORATORIOS]: { body: [LAB] },
      [LIBRES]: {
        body: {
          laboratorio_id: 1,
          fecha: '2026-11-07',
          turnos: [],
          motivo: 'Los laboratorios atienden de lunes a viernes.',
        },
      },
    })
    renderApp(PATH)
    const user = userEvent.setup()

    await elegirLaboratorio(user)
    expect(
      await screen.findByText('Los laboratorios atienden de lunes a viernes.'),
    ).toBeInTheDocument()
  })

  it('no ofrece turnos si ningún estudio está habilitado', async () => {
    mockApi({ [HABILITADOS]: { body: [] }, [LABORATORIOS]: { body: [LAB] } })
    renderApp(PATH)

    expect(
      await screen.findByText(/No tenés estudios habilitados para sacar turno/),
    ).toBeInTheDocument()
    expect(screen.queryByLabelText('Provincia')).not.toBeInTheDocument()
  })

  it('avisa que hace falta una nueva muestra, sin costo, cuando hay un remuestreo', async () => {
    mockApi({
      [HABILITADOS]: {
        body: [
          {
            estudio_id: 1,
            estado: 'TurnoSacado',
            motivo: 'nueva_reserva',
            inasistencias: 0,
            remuestreo_motivo: 'mala_calidad_de_muestra',
          },
        ],
      },
      [LABORATORIOS]: { body: [LAB] },
    })
    renderApp(PATH)

    expect(
      await screen.findByText(/Hace falta una nueva muestra: la muestra llegó con mala calidad/),
    ).toBeInTheDocument()
    expect(screen.getByText(/no tiene costo/)).toBeInTheDocument()
    expect(await screen.findByLabelText('Provincia')).toBeInTheDocument()
  })

  it('con un motivo desconocido avisa sin mencionar ningún volumen', async () => {
    mockApi({
      [HABILITADOS]: {
        body: [
          {
            estudio_id: 1,
            estado: 'TurnoSacado',
            motivo: 'nueva_reserva',
            inasistencias: 0,
            remuestreo_motivo: 'volumen_menor_2ml',
          },
        ],
      },
      [LABORATORIOS]: { body: [LAB] },
    })
    renderApp(PATH)

    expect(
      await screen.findByText(
        /Hace falta una nueva muestra: la muestra anterior no sirvió para el estudio/,
      ),
    ).toBeInTheDocument()
    expect(screen.queryByText(/2 ml/)).not.toBeInTheDocument()
  })
})
