import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { mockApi, renderApp, sentTo, startTestSession } from '../../test-utils'

const PATH = '/administrativo_laboratorio/autorizaciones'
const BANDEJA = 'GET /presupuesto_pago/autorizaciones-pendientes'
const RESPONDER = 'POST /presupuesto_pago/estudios/1/autorizacion'
const ACTUALIZAR = 'POST /presupuesto_pago/estudios/1/autorizacion/actualizar-estado'

const PENDIENTE = {
  estudio_id: 1,
  paciente: 'Lucía Fernández',
  obra_social: 'OSDE',
  porcentaje: 80,
  importe_usd: 500,
  estado_estudio: 'Creado',
  motivo_rechazo: null,
  con_demanda: false,
  demanda_nombre: null,
}

afterEach(() => vi.unstubAllGlobals())
beforeEach(() => {
  localStorage.clear()
  startTestSession('administrativo_laboratorio')
})

describe('Registrar la autorización de la obra social', () => {
  it('registra la autorización y la saca de la bandeja', async () => {
    let pendientes = [PENDIENTE]
    const mock = mockApi({
      [BANDEJA]: () => ({ body: pendientes }),
      [RESPONDER]: () => {
        pendientes = []
        return {
          body: {
            estudio_id: 1,
            estado: 'Autorizado',
            resultado: 'Autorizado',
            paciente_avisado: true,
          },
        }
      },
    })
    renderApp(PATH)
    const user = userEvent.setup()

    await user.click(await screen.findByRole('button', { name: /Lucía Fernández/ }))
    expect(screen.getByText('OSDE', { selector: 'strong' })).toBeInTheDocument()
    await user.click(screen.getByLabelText('Autorizado'))
    await user.click(screen.getByRole('button', { name: 'Registrar la respuesta' }))
    await user.click(screen.getByRole('button', { name: 'Registrar la autorización' }))

    expect(await screen.findByRole('status')).toHaveTextContent(
      'Respuesta registrada: estudio Autorizado. El paciente recibió un aviso.',
    )
    expect(await screen.findByText('No hay autorizaciones pendientes.')).toBeInTheDocument()
    expect(sentTo(mock, RESPONDER)).toEqual([{ resultado: 'Autorizado' }])
  })

  it('el rechazo exige el motivo y lo envía', async () => {
    const mock = mockApi({
      [BANDEJA]: { body: [PENDIENTE] },
      [RESPONDER]: {
        body: {
          estudio_id: 1,
          estado: 'Rechazado',
          resultado: 'Rechazado',
          paciente_avisado: true,
        },
      },
    })
    renderApp(PATH)
    const user = userEvent.setup()

    await user.click(await screen.findByRole('button', { name: /Lucía Fernández/ }))
    await user.click(screen.getByLabelText('Rechazado'))
    const registrar = screen.getByRole('button', { name: 'Registrar la respuesta' })
    expect(registrar).toBeDisabled()

    await user.type(screen.getByLabelText('Motivo del rechazo'), 'No está en el nomenclador')
    await user.click(registrar)
    await user.click(screen.getByRole('button', { name: 'Registrar el rechazo' }))

    expect(await screen.findByRole('status')).toHaveTextContent('estudio Rechazado')
    expect(sentTo(mock, RESPONDER)).toEqual([
      { resultado: 'Rechazado', motivo: 'No está en el nomenclador' },
    ])
  })

  it('muestra el error del servidor', async () => {
    mockApi({
      [BANDEJA]: { body: [PENDIENTE] },
      [RESPONDER]: {
        status: 409,
        body: { detalle: 'El estudio no tiene una autorización de la obra social pendiente.' },
      },
    })
    renderApp(PATH)
    const user = userEvent.setup()

    await user.click(await screen.findByRole('button', { name: /Lucía Fernández/ }))
    await user.click(screen.getByLabelText('Autorizado'))
    await user.click(screen.getByRole('button', { name: 'Registrar la respuesta' }))
    await user.click(screen.getByRole('button', { name: 'Registrar la autorización' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('autorización de la obra social')
  })

  it('muestra la demanda del paciente y permite descargarla antes de responder', async () => {
    const fetchMock = mockApi({
      [BANDEJA]: {
        body: [
          {
            ...PENDIENTE,
            estado_estudio: 'Rechazado',
            motivo_rechazo: 'No cubre estudios genéticos.',
            con_demanda: true,
            demanda_nombre: 'fallo.pdf',
          },
        ],
      },
      'GET /presupuesto_pago/estudios/1/demanda': { body: {} },
    })
    URL.createObjectURL = vi.fn(() => 'blob:demanda')
    URL.revokeObjectURL = vi.fn()
    renderApp(PATH)
    const user = userEvent.setup()

    expect(await screen.findByText(/OSDE · con demanda/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /Lucía Fernández/ }))
    expect(screen.getByText(/No cubre estudios genéticos./)).toBeInTheDocument()
    expect(screen.getByText(/fallo.pdf/)).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Descargar la demanda' }))
    await vi.waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining('/presupuesto_pago/estudios/1/demanda'),
        expect.anything(),
      ),
    )
  })
})

const CON_DEMANDA = {
  ...PENDIENTE,
  estado_estudio: 'Rechazado',
  motivo_rechazo: 'No cubre estudios genéticos.',
  con_demanda: true,
  demanda_nombre: 'fallo.pdf',
}
const REGISTRADA = {
  estudio_id: 1,
  estado: 'Autorizado',
  resultado: 'Autorizado',
  paciente_avisado: true,
}

function solicitud(estado: string, extra: Record<string, unknown> = {}) {
  return {
    estudio_id: 1,
    estado_estudio: 'Creado',
    estado_solicitud: estado,
    porcentaje: null,
    motivo_rechazo: null,
    demandas_presentadas: 0,
    actualizado: false,
    ...extra,
  }
}

describe('Actualizar el estado de la solicitud', () => {
  it('consulta a la obra social y muestra que todavía no respondió', async () => {
    const mock = mockApi({
      [BANDEJA]: { body: [PENDIENTE] },
      [ACTUALIZAR]: { body: solicitud('pendiente') },
    })
    renderApp(PATH)
    const user = userEvent.setup()

    await user.click(await screen.findByRole('button', { name: /Lucía Fernández/ }))
    await user.click(screen.getByRole('button', { name: 'Actualizar estado' }))

    expect(await screen.findByRole('status')).toHaveTextContent(
      'Estado en la obra social: Pendiente. Todavía no respondió.',
    )
    expect(mock.mock.calls.filter(([, init]) => init?.method === 'POST')).toHaveLength(1)
    // reading only: the study stays in the tray and nothing was answered
    expect(screen.getByRole('button', { name: /Lucía Fernández/ })).toBeInTheDocument()
  })

  it.each([
    [
      'demanda_en_curso',
      { demandas_presentadas: 2, motivo_rechazo: 'No cubre.' },
      ['Estado en la obra social: Demanda en curso.', '2 presentadas'],
    ],
    ['demanda_en_curso', { demandas_presentadas: 1 }, ['1 presentada)']],
    [
      'rechazada',
      { motivo_rechazo: 'Falta la orden médica' },
      ['Estado en la obra social: Rechazada.', 'Motivo: Falta la orden médica'],
    ],
    ['autorizada', { porcentaje: 72 }, ['Estado en la obra social: Autorizada.', 'Cubre el 72%.']],
  ])('muestra el estado %s', async (estado, extra, textos) => {
    mockApi({
      [BANDEJA]: { body: [PENDIENTE] },
      [ACTUALIZAR]: { body: solicitud(estado, extra) },
    })
    renderApp(PATH)
    const user = userEvent.setup()

    await user.click(await screen.findByRole('button', { name: /Lucía Fernández/ }))
    await user.click(screen.getByRole('button', { name: 'Actualizar estado' }))

    const aviso = await screen.findByRole('status')
    for (const texto of textos) expect(aviso).toHaveTextContent(texto)
  })

  it('si la obra social ya había respondido afuera, muestra la respuesta y saca el estudio de la bandeja', async () => {
    let pendientes = [PENDIENTE]
    mockApi({
      [BANDEJA]: () => ({ body: pendientes }),
      [ACTUALIZAR]: () => {
        pendientes = []
        return {
          body: solicitud('autorizada', {
            estado_estudio: 'Autorizado',
            porcentaje: 72,
            actualizado: true,
          }),
        }
      },
    })
    renderApp(PATH)
    const user = userEvent.setup()

    await user.click(await screen.findByRole('button', { name: /Lucía Fernández/ }))
    await user.click(screen.getByRole('button', { name: 'Actualizar estado' }))

    const avisos = await screen.findAllByRole('status')
    const texto = avisos.map((a) => a.textContent).join(' ')
    expect(texto).toContain('La obra social ya había respondido fuera de GenLab')
    expect(texto).toContain('Estado en la obra social: Autorizada. Cubre el 72%.')
    expect(texto).toContain('El estudio 1 pasó a Autorizado.')
    expect(await screen.findByText('No hay autorizaciones pendientes.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Actualizar estado' })).not.toBeInTheDocument()
  })

  it('mientras consulta muestra que está cargando y no deja actualizar dos veces ni registrar', async () => {
    const mock = mockApi({
      [BANDEJA]: { body: [PENDIENTE] },
      [ACTUALIZAR]: { body: solicitud('pendiente') },
    })
    const original = mock.getMockImplementation()!
    let soltar: () => void = () => {}
    const espera = new Promise<void>((resolver) => {
      soltar = resolver
    })
    mock.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (String(input).endsWith('actualizar-estado')) await espera
      return original(input, init)
    })
    renderApp(PATH)
    const user = userEvent.setup()

    await user.click(await screen.findByRole('button', { name: /Lucía Fernández/ }))
    await user.click(screen.getByRole('button', { name: 'Actualizar estado' }))

    expect(await screen.findByText('Consultando a la obra social…')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Actualizar estado' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Actualizar estado' })).toHaveAttribute(
      'aria-busy',
      'true',
    )
    expect(screen.getByRole('button', { name: 'Registrar la respuesta' })).toBeDisabled()

    soltar()
    expect(await screen.findByText(/Todavía no respondió/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Actualizar estado' })).toBeEnabled()
    // Nothing is preselected, so it stays disabled until the outcome is chosen.
    await user.click(screen.getByLabelText('Autorizado'))
    expect(screen.getByRole('button', { name: 'Registrar la respuesta' })).toBeEnabled()
  })

  it('si el módulo de obras sociales no está disponible lo dice y deja reintentar', async () => {
    mockApi({
      [BANDEJA]: { body: [PENDIENTE] },
      [ACTUALIZAR]: {
        status: 503,
        body: { detalle: "El módulo externo 'obras_sociales' no está disponible." },
      },
    })
    renderApp(PATH)
    const user = userEvent.setup()

    await user.click(await screen.findByRole('button', { name: /Lucía Fernández/ }))
    await user.click(screen.getByRole('button', { name: 'Actualizar estado' }))

    const error = await screen.findByRole('alert')
    expect(error).toHaveTextContent('El módulo de obras sociales no está disponible')
    expect(error).toHaveTextContent('no se cambió nada')
    // nothing technical in the message, and the study is still there to try again
    expect(error).not.toHaveTextContent('obras_sociales')
    expect(screen.getByRole('button', { name: 'Actualizar estado' })).toBeEnabled()
  })

  it('muestra el error que devuelve el servidor, por ejemplo si el estudio no tiene solicitud', async () => {
    mockApi({
      [BANDEJA]: { body: [PENDIENTE] },
      [ACTUALIZAR]: {
        status: 409,
        body: { detalle: 'El estudio no tiene una solicitud en el módulo de obras sociales.' },
      },
    })
    renderApp(PATH)
    const user = userEvent.setup()

    await user.click(await screen.findByRole('button', { name: /Lucía Fernández/ }))
    await user.click(screen.getByRole('button', { name: 'Actualizar estado' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('no tiene una solicitud')
  })
})

describe('Porcentaje de cobertura de la demanda', () => {
  async function abrirLaDemanda(user: ReturnType<typeof userEvent.setup>) {
    await user.click(await screen.findByRole('button', { name: /Lucía Fernández/ }))
    await user.click(screen.getByLabelText('Autorizado'))
  }
  const CAMPO = 'Porcentaje de cobertura de la demanda (opcional)'

  it('es opcional: sin escribir nada no se envía porcentaje', async () => {
    const mock = mockApi({ [BANDEJA]: { body: [CON_DEMANDA] }, [RESPONDER]: { body: REGISTRADA } })
    renderApp(PATH)
    const user = userEvent.setup()

    await abrirLaDemanda(user)
    await user.click(screen.getByLabelText('Autorizado'))
    await user.click(screen.getByRole('button', { name: 'Registrar la respuesta' }))
    await user.click(screen.getByRole('button', { name: 'Registrar la autorización' }))

    expect(await screen.findByRole('status')).toHaveTextContent('Respuesta registrada')
    expect(sentTo(mock, RESPONDER)).toEqual([{ resultado: 'Autorizado' }])
  })

  it('lo envía como número y avisa que se guarda lo que responde el módulo, redondeado', async () => {
    const mock = mockApi({
      [BANDEJA]: { body: [CON_DEMANDA] },
      [RESPONDER]: { body: { ...REGISTRADA, porcentaje: 100 } },
    })
    renderApp(PATH)
    const user = userEvent.setup()

    await abrirLaDemanda(user)
    expect(screen.getByText(/Se guarda el porcentaje que responde el módulo/)).toBeInTheDocument()
    expect(screen.getByText(/redondeado a un número entero/)).toBeInTheDocument()
    await user.type(screen.getByLabelText(CAMPO), '100')
    await user.click(screen.getByLabelText('Autorizado'))
    await user.click(screen.getByRole('button', { name: 'Registrar la respuesta' }))
    await user.click(screen.getByRole('button', { name: 'Registrar la autorización' }))

    expect(await screen.findByRole('status')).toHaveTextContent(
      'Respuesta registrada: estudio Autorizado (la obra social cubre el 100%).',
    )
    expect(sentTo(mock, RESPONDER)).toEqual([{ resultado: 'Autorizado', porcentaje: 100 }])
  })

  it.each([
    ['0', 0],
    ['100', 100],
    ['72.5', 72.5],
    ['72,5', 72.5],
    ['33.33', 33.33],
    ['  50 ', 50],
  ])('acepta %s (de 0 a 100, hasta 2 decimales)', async (texto, numero) => {
    const mock = mockApi({ [BANDEJA]: { body: [CON_DEMANDA] }, [RESPONDER]: { body: REGISTRADA } })
    renderApp(PATH)
    const user = userEvent.setup()

    await abrirLaDemanda(user)
    await user.type(screen.getByLabelText(CAMPO), texto)
    await user.click(screen.getByRole('button', { name: 'Registrar la respuesta' }))
    await user.click(screen.getByRole('button', { name: 'Registrar la autorización' }))

    await screen.findByRole('status')
    expect(sentTo(mock, RESPONDER)).toEqual([{ resultado: 'Autorizado', porcentaje: numero }])
  })

  it.each([
    ['101', 'no puede superar el 100'],
    ['100,01', 'no puede superar el 100'],
    ['-1', 'de 0 a 100, con hasta 2 decimales'],
    ['12.345', 'de 0 a 100, con hasta 2 decimales'],
    ['abc', 'de 0 a 100, con hasta 2 decimales'],
    ['5%', 'de 0 a 100, con hasta 2 decimales'],
  ])('rechaza %s antes de enviar, con el error en el campo', async (texto, mensaje) => {
    const mock = mockApi({ [BANDEJA]: { body: [CON_DEMANDA] }, [RESPONDER]: { body: REGISTRADA } })
    renderApp(PATH)
    const user = userEvent.setup()

    await abrirLaDemanda(user)
    await user.type(screen.getByLabelText(CAMPO), texto)

    const campo = screen.getByLabelText(CAMPO)
    expect(campo).toHaveAttribute('aria-invalid', 'true')
    expect(document.getElementById(campo.getAttribute('aria-describedby')!)).toHaveTextContent(
      mensaje,
    )
    expect(screen.getByRole('button', { name: 'Registrar la respuesta' })).toBeDisabled()
    expect(sentTo(mock, RESPONDER)).toEqual([])
  })

  it('se corrige el valor y se puede enviar', async () => {
    const mock = mockApi({ [BANDEJA]: { body: [CON_DEMANDA] }, [RESPONDER]: { body: REGISTRADA } })
    renderApp(PATH)
    const user = userEvent.setup()

    await abrirLaDemanda(user)
    await user.type(screen.getByLabelText(CAMPO), '150')
    expect(screen.getByRole('button', { name: 'Registrar la respuesta' })).toBeDisabled()
    await user.clear(screen.getByLabelText(CAMPO))
    await user.type(screen.getByLabelText(CAMPO), '90')
    await user.click(screen.getByLabelText('Autorizado'))
    await user.click(screen.getByRole('button', { name: 'Registrar la respuesta' }))
    await user.click(screen.getByRole('button', { name: 'Registrar la autorización' }))

    await screen.findByRole('status')
    expect(sentTo(mock, RESPONDER)).toEqual([{ resultado: 'Autorizado', porcentaje: 90 }])
  })

  it('solo aparece en la demanda, y solo al autorizar', async () => {
    mockApi({ [BANDEJA]: { body: [PENDIENTE, { ...CON_DEMANDA, estudio_id: 2 }] } })
    renderApp(PATH)
    const user = userEvent.setup()

    // an ordinary request has no field
    await user.click(await screen.findByRole('button', { name: /Estudio 1/ }))
    expect(screen.queryByLabelText(CAMPO)).not.toBeInTheDocument()
    // a demanda has it when authorizing, and not when rejecting
    await user.click(screen.getByRole('button', { name: /Estudio 2/ }))
    expect(screen.queryByLabelText(CAMPO)).not.toBeInTheDocument()
    await user.click(screen.getByLabelText('Autorizado'))
    expect(screen.getByLabelText(CAMPO)).toBeInTheDocument()
    await user.click(screen.getByLabelText('Rechazado'))
    expect(screen.queryByLabelText(CAMPO)).not.toBeInTheDocument()
  })

  it('un rechazo de la demanda no manda porcentaje aunque se haya escrito uno', async () => {
    const mock = mockApi({
      [BANDEJA]: { body: [CON_DEMANDA] },
      [RESPONDER]: { body: { ...REGISTRADA, estado: 'Rechazado', resultado: 'Rechazado' } },
    })
    renderApp(PATH)
    const user = userEvent.setup()

    await abrirLaDemanda(user)
    await user.type(screen.getByLabelText(CAMPO), '80')
    await user.click(screen.getByLabelText('Rechazado'))
    await user.type(screen.getByLabelText('Motivo del rechazo'), 'Sigue sin cubrirlo')
    await user.click(screen.getByRole('button', { name: 'Registrar la respuesta' }))
    await user.click(screen.getByRole('button', { name: 'Registrar el rechazo' }))

    await screen.findByRole('status')
    expect(sentTo(mock, RESPONDER)).toEqual([
      { resultado: 'Rechazado', motivo: 'Sigue sin cubrirlo' },
    ])
  })
})

describe('Motivo del rechazo', () => {
  async function rechazar(user: ReturnType<typeof userEvent.setup>) {
    await user.click(await screen.findByRole('button', { name: /Lucía Fernández/ }))
    await user.click(screen.getByLabelText('Rechazado'))
  }

  it('explica el mínimo antes de escribir, sin marcar error', async () => {
    mockApi({ [BANDEJA]: { body: [PENDIENTE] } })
    renderApp(PATH)
    const user = userEvent.setup()

    await rechazar(user)

    expect(screen.getByText('Mínimo 3 caracteres (lo pide el módulo).')).toBeInTheDocument()
    expect(screen.getByLabelText('Motivo del rechazo')).not.toHaveAttribute('aria-invalid')
    expect(screen.getByRole('button', { name: 'Registrar la respuesta' })).toBeDisabled()
  })

  it.each(['a', 'ab', '  ab  ', 'a   '])(
    'con "%s" (menos de 3 caracteres) muestra el error y no envía',
    async (texto) => {
      const mock = mockApi({ [BANDEJA]: { body: [PENDIENTE] } })
      renderApp(PATH)
      const user = userEvent.setup()

      await rechazar(user)
      await user.type(screen.getByLabelText('Motivo del rechazo'), texto)

      expect(screen.getByText('El motivo necesita al menos 3 caracteres.')).toBeInTheDocument()
      expect(screen.getByLabelText('Motivo del rechazo')).toHaveAttribute('aria-invalid', 'true')
      expect(screen.getByRole('button', { name: 'Registrar la respuesta' })).toBeDisabled()
      expect(sentTo(mock, RESPONDER)).toEqual([])
    },
  )

  it('con 3 caracteres se va el error y se envía el motivo sin espacios de más', async () => {
    const mock = mockApi({
      [BANDEJA]: { body: [PENDIENTE] },
      [RESPONDER]: { body: { ...REGISTRADA, estado: 'Rechazado', resultado: 'Rechazado' } },
    })
    renderApp(PATH)
    const user = userEvent.setup()

    await rechazar(user)
    await user.type(screen.getByLabelText('Motivo del rechazo'), ' ab')
    expect(screen.getByText('El motivo necesita al menos 3 caracteres.')).toBeInTheDocument()
    await user.type(screen.getByLabelText('Motivo del rechazo'), 'c ')

    expect(screen.queryByText('El motivo necesita al menos 3 caracteres.')).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Registrar la respuesta' }))
    await user.click(screen.getByRole('button', { name: 'Registrar el rechazo' }))

    await screen.findByRole('status')
    expect(sentTo(mock, RESPONDER)).toEqual([{ resultado: 'Rechazado', motivo: 'abc' }])
  })

  it('al salir del campo vacío marca el error', async () => {
    mockApi({ [BANDEJA]: { body: [PENDIENTE] } })
    renderApp(PATH)
    const user = userEvent.setup()

    await rechazar(user)
    await user.click(screen.getByLabelText('Motivo del rechazo'))
    await user.tab()

    expect(screen.getByText('El motivo necesita al menos 3 caracteres.')).toBeInTheDocument()
  })
})

describe('Registrar la respuesta con el módulo de obras sociales caído', () => {
  it('lo dice con claridad y el estudio sigue en la bandeja', async () => {
    mockApi({
      [BANDEJA]: { body: [PENDIENTE] },
      [RESPONDER]: { status: 503, body: { detalle: "El módulo externo 'obras_sociales' falló." } },
    })
    renderApp(PATH)
    const user = userEvent.setup()

    await user.click(await screen.findByRole('button', { name: /Lucía Fernández/ }))
    await user.click(screen.getByLabelText('Autorizado'))
    await user.click(screen.getByRole('button', { name: 'Registrar la respuesta' }))
    await user.click(screen.getByRole('button', { name: 'Registrar la autorización' }))

    const error = await screen.findByRole('alert')
    expect(error).toHaveTextContent('El módulo de obras sociales no está disponible')
    expect(
      within(screen.getByRole('table', { name: 'Autorizaciones pendientes' })).getByRole('button', {
        name: /Lucía Fernández/,
      }),
    ).toBeInTheDocument()
  })
})

describe('Confirmación antes de registrar la respuesta', () => {
  async function abrir(user: ReturnType<typeof userEvent.setup>) {
    await user.click(await screen.findByRole('button', { name: /Lucía Fernández/ }))
  }

  it('no preselecciona la respuesta y explica por qué no se puede registrar', async () => {
    mockApi({ [BANDEJA]: { body: [PENDIENTE] } })
    renderApp(PATH)
    const user = userEvent.setup()

    await abrir(user)

    expect(screen.getByLabelText('Autorizado')).not.toBeChecked()
    expect(screen.getByLabelText('Rechazado')).not.toBeChecked()
    const boton = screen.getByRole('button', { name: 'Registrar la respuesta' })
    expect(boton).toBeDisabled()
    expect(boton).toHaveAccessibleDescription('Elegí si la obra social autorizó o rechazó.')
  })

  it('al rechazar sin motivo dice qué falta', async () => {
    mockApi({ [BANDEJA]: { body: [PENDIENTE] } })
    renderApp(PATH)
    const user = userEvent.setup()

    await abrir(user)
    await user.click(screen.getByLabelText('Rechazado'))

    expect(
      screen.getByRole('button', { name: 'Registrar la respuesta' }),
    ).toHaveAccessibleDescription('Escribí el motivo del rechazo (al menos 3 caracteres).')
  })

  it('pide confirmación para autorizar y no registra nada hasta confirmar', async () => {
    const mock = mockApi({ [BANDEJA]: { body: [PENDIENTE] }, [RESPONDER]: { body: REGISTRADA } })
    renderApp(PATH)
    const user = userEvent.setup()

    await abrir(user)
    await user.click(screen.getByLabelText('Autorizado'))
    await user.click(screen.getByRole('button', { name: 'Registrar la respuesta' }))

    const dialogo = screen.getByRole('dialog', {
      name: '¿Registrar la autorización del estudio 1?',
    })
    expect(dialogo).toHaveAccessibleDescription(
      /El estudio pasa a Autorizado y se avisa al paciente/,
    )
    expect(sentTo(mock, RESPONDER)).toEqual([])
  })

  it('pide confirmación para rechazar, con el botón en rojo y el foco en Cancelar', async () => {
    const mock = mockApi({ [BANDEJA]: { body: [PENDIENTE] } })
    renderApp(PATH)
    const user = userEvent.setup()

    await abrir(user)
    await user.click(screen.getByLabelText('Rechazado'))
    await user.type(screen.getByLabelText('Motivo del rechazo'), 'No cubre')
    await user.click(screen.getByRole('button', { name: 'Registrar la respuesta' }))

    const dialogo = screen.getByRole('dialog', { name: '¿Registrar el rechazo del estudio 1?' })
    expect(dialogo).toHaveAccessibleDescription(/No se puede deshacer/)
    expect(screen.getByRole('button', { name: 'Registrar el rechazo' })).toBeInTheDocument()
    expect(sentTo(mock, RESPONDER)).toEqual([])
  })

  it('cancelar cierra el diálogo y conserva el formulario sin registrar nada', async () => {
    const mock = mockApi({ [BANDEJA]: { body: [PENDIENTE] } })
    renderApp(PATH)
    const user = userEvent.setup()

    await abrir(user)
    await user.click(screen.getByLabelText('Rechazado'))
    await user.type(screen.getByLabelText('Motivo del rechazo'), 'No cubre')
    await user.click(screen.getByRole('button', { name: 'Registrar la respuesta' }))
    await user.click(screen.getByRole('button', { name: 'Cancelar' }))

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(screen.getByLabelText('Motivo del rechazo')).toHaveValue('No cubre')
    expect(sentTo(mock, RESPONDER)).toEqual([])
  })

  it('confirmar registra la respuesta una sola vez', async () => {
    const mock = mockApi({ [BANDEJA]: { body: [PENDIENTE] }, [RESPONDER]: { body: REGISTRADA } })
    renderApp(PATH)
    const user = userEvent.setup()

    await abrir(user)
    await user.click(screen.getByLabelText('Autorizado'))
    await user.click(screen.getByRole('button', { name: 'Registrar la respuesta' }))
    await user.click(screen.getByRole('button', { name: 'Registrar la autorización' }))

    await screen.findByRole('status')
    expect(sentTo(mock, RESPONDER)).toHaveLength(1)
  })

  it('el botón para descargar la demanda tiene un área táctil cómoda', async () => {
    mockApi({
      [BANDEJA]: {
        body: [
          { ...PENDIENTE, con_demanda: true, demanda_nombre: 'fallo.pdf', motivo_rechazo: 'x' },
        ],
      },
    })
    renderApp(PATH)
    const user = userEvent.setup()

    await abrir(user)

    expect(screen.getByRole('button', { name: 'Descargar la demanda' })).toHaveClass('min-h-11')
  })
})

describe('Navigation from study notifications', () => {
  const SECOND_STUDY = {
    ...PENDIENTE,
    estudio_id: 2,
    paciente: 'Sofía Ramírez',
  }

  const UNAVAILABLE_MESSAGE = 'El estudio solicitado no está disponible para autorización.'

  it('automatically selects the study requested in the URL', async () => {
    mockApi({
      [BANDEJA]: {
        body: [SECOND_STUDY, CON_DEMANDA],
      },
    })

    renderApp(`${PATH}?study_id=1`)

    expect(
      await screen.findByRole('button', {
        name: 'Descargar la demanda',
      }),
    ).toBeInTheDocument()

    expect(
      screen.getByRole('button', {
        name: /Estudio 1/,
      }),
    ).toHaveAttribute('aria-pressed', 'true')

    expect(
      screen.getByRole('button', {
        name: /Estudio 2/,
      }),
    ).toHaveAttribute('aria-pressed', 'false')

    expect(screen.getByText(/fallo.pdf/)).toBeInTheDocument()
  })

  it('allows selecting another pending study manually', async () => {
    mockApi({
      [BANDEJA]: {
        body: [CON_DEMANDA, SECOND_STUDY],
      },
    })

    renderApp(`${PATH}?study_id=1`)

    const user = userEvent.setup()

    await screen.findByRole('button', {
      name: 'Descargar la demanda',
    })

    await user.click(
      screen.getByRole('button', {
        name: /Estudio 2/,
      }),
    )

    expect(
      screen.getByRole('button', {
        name: /Estudio 2/,
      }),
    ).toHaveAttribute('aria-pressed', 'true')

    expect(
      screen.getByText('Sofía Ramírez', {
        selector: 'strong',
      }),
    ).toBeInTheDocument()

    expect(
      screen.queryByRole('button', {
        name: 'Descargar la demanda',
      }),
    ).not.toBeInTheDocument()
  })

  it('does not select a study absent from the pending tray', async () => {
    mockApi({
      [BANDEJA]: {
        body: [PENDIENTE],
      },
    })

    renderApp(`${PATH}?study_id=999`)

    expect(await screen.findByText(UNAVAILABLE_MESSAGE)).toBeInTheDocument()

    expect(
      screen.queryByRole('button', {
        name: 'Registrar la respuesta',
      }),
    ).not.toBeInTheDocument()

    expect(
      screen.getByRole('button', {
        name: /Estudio 1/,
      }),
    ).toHaveAttribute('aria-pressed', 'false')
  })

  it.each(['0', '-1', 'abc', '1.5', '1e0', '9007199254740992'])(
    'rejects an invalid study identifier: %s',
    async (studyId) => {
      mockApi({
        [BANDEJA]: {
          body: [PENDIENTE],
        },
      })

      renderApp(`${PATH}?study_id=${studyId}`)

      expect(await screen.findByText(UNAVAILABLE_MESSAGE)).toBeInTheDocument()

      expect(
        screen.queryByRole('button', {
          name: 'Registrar la respuesta',
        }),
      ).not.toBeInTheDocument()
    },
  )

  it('allows returning to the pending tray from an unavailable study', async () => {
    mockApi({
      [BANDEJA]: {
        body: [PENDIENTE],
      },
    })

    renderApp(`${PATH}?study_id=999`)

    const user = userEvent.setup()

    await screen.findByText(UNAVAILABLE_MESSAGE)

    await user.click(
      screen.getByRole('button', {
        name: 'Ver todas las autorizaciones pendientes',
      }),
    )

    expect(screen.queryByText(UNAVAILABLE_MESSAGE)).not.toBeInTheDocument()

    await user.click(
      screen.getByRole('button', {
        name: /Estudio 1/,
      }),
    )

    expect(
      screen.getByRole('button', {
        name: 'Registrar la respuesta',
      }),
    ).toBeInTheDocument()
  })

  it('preserves normal navigation without a study identifier', async () => {
    mockApi({
      [BANDEJA]: {
        body: [PENDIENTE],
      },
    })

    renderApp(PATH)

    expect(
      await screen.findByRole('button', {
        name: /Estudio 1/,
      }),
    ).toHaveAttribute('aria-pressed', 'false')

    expect(screen.queryByText(UNAVAILABLE_MESSAGE)).not.toBeInTheDocument()

    expect(
      screen.queryByRole('button', {
        name: 'Registrar la respuesta',
      }),
    ).not.toBeInTheDocument()
  })

  it('clears the selected study after registering the response', async () => {
    let pendingStudies = [CON_DEMANDA]

    const mock = mockApi({
      [BANDEJA]: () => ({
        body: pendingStudies,
      }),

      [RESPONDER]: () => {
        pendingStudies = []

        return {
          body: REGISTRADA,
        }
      },
    })

    renderApp(`${PATH}?study_id=1`)

    const user = userEvent.setup()

    const registerButton = await screen.findByRole('button', {
      name: 'Registrar la respuesta',
    })

    expect(registerButton).toBeDisabled()

    expect(screen.getByLabelText('Autorizado')).not.toBeChecked()
    expect(screen.getByLabelText('Rechazado')).not.toBeChecked()

    await user.click(screen.getByLabelText('Autorizado'))

    expect(registerButton).toBeEnabled()

    await user.click(registerButton)

    const confirmationDialog = await screen.findByRole('dialog', {
      name: '¿Registrar la autorización del estudio 1?',
    })

    expect(sentTo(mock, RESPONDER)).toEqual([])

    await user.click(
      within(confirmationDialog).getByRole('button', {
        name: 'Registrar la autorización',
      }),
    )

    expect(await screen.findByText('No hay autorizaciones pendientes.')).toBeInTheDocument()

    expect(screen.queryByText(UNAVAILABLE_MESSAGE)).not.toBeInTheDocument()

    expect(
      screen.queryByRole('button', {
        name: 'Registrar la respuesta',
      }),
    ).not.toBeInTheDocument()

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()

    expect(sentTo(mock, RESPONDER)).toEqual([{ resultado: 'Autorizado' }])
  })

  it('clears the selected study after an external authorization', async () => {
    let pendingStudies = [CON_DEMANDA]

    mockApi({
      [BANDEJA]: () => ({
        body: pendingStudies,
      }),

      [ACTUALIZAR]: () => {
        pendingStudies = []

        return {
          body: solicitud('autorizada', {
            estado_estudio: 'Autorizado',
            porcentaje: 100,
            actualizado: true,
          }),
        }
      },
    })

    renderApp(`${PATH}?study_id=1`)

    const user = userEvent.setup()

    await user.click(
      await screen.findByRole('button', {
        name: 'Actualizar estado',
      }),
    )

    expect(await screen.findByText('No hay autorizaciones pendientes.')).toBeInTheDocument()

    expect(screen.queryByText(UNAVAILABLE_MESSAGE)).not.toBeInTheDocument()

    expect(
      screen.queryByRole('button', {
        name: 'Registrar la respuesta',
      }),
    ).not.toBeInTheDocument()
  })
})
