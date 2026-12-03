import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { navigation } from '../../lib/mercadopago'
import { mockApi, renderApp, startTestSession } from '../../test-utils'

const PATH = '/paciente/pagar-con-mercadopago'
const ESTUDIOS = 'GET /presupuesto_pago/mis-estudios'
const CONDICIONES = 'GET /presupuesto_pago/mis-estudios/1/pago-mercadopago'
const CREAR = 'POST /presupuesto_pago/mis-estudios/1/pago-mercadopago'
const INIT_POINT = 'https://www.mercadopago.com.ar/checkout/v1/redirect?pref_id=PREF-1'

const CREADO = { id: 1, estado: 'Creado', cantidad_genes: 8, importe_usd: 590, cobertura: null }
const CONDICIONES_SIN_CUPON = {
  estudio_id: 1,
  importe_original_usd: 590,
  importe_usd: 590,
  importe_original_ars: 590000,
  importe_ars: 590000,
  cupon: null,
  moneda: 'ARS',
  importe: 590000,
  cuotas_maximas: 6,
}
const CHECKOUT = { ...CONDICIONES_SIN_CUPON, init_point: INIT_POINT, preference_id: 'PREF-1' }

afterEach(() => vi.restoreAllMocks())
beforeEach(() => {
  localStorage.clear()
  startTestSession('paciente')
})

describe('Pagar con Mercado Pago: antes de pagar', () => {
  it('muestra el importe, las cuotas y el medio de pago', async () => {
    mockApi({ [ESTUDIOS]: { body: [CREADO] }, [CONDICIONES]: { body: CONDICIONES_SIN_CUPON } })
    renderApp(PATH)

    expect(await screen.findByText('USD 590', { selector: 'strong' })).toBeInTheDocument()
    expect(screen.getByText(/Mercado Pago te cobra/)).toHaveTextContent('$ 590.000,00')
    expect(screen.getByText(/hasta 6 cuotas con tarjeta de crédito/)).toBeInTheDocument()
    expect(screen.getByText(/Mercado Pago puede sumar un costo de financiación/)).toBeVisible()
    expect(screen.getByText(/Elegís la cantidad al pagar en Mercado Pago/)).toBeInTheDocument()
    expect(screen.getByText(/tarjeta de crédito o de débito, o dinero en tu cuenta/)).toBeVisible()
    expect(screen.getByRole('button', { name: 'Pagar con Mercado Pago' })).toBeEnabled()
    expect(
      within(screen.getByRole('main')).getByRole('link', { name: 'Pagar el estudio' }),
    ).toHaveAttribute('href', '/paciente/pago')
  })

  it('muestra el importe con el cupón aplicado', async () => {
    mockApi({
      [ESTUDIOS]: { body: [CREADO] },
      [CONDICIONES]: {
        body: {
          ...CONDICIONES_SIN_CUPON,
          cupon: 'CUP-0001',
          importe_usd: 472,
          importe_ars: 472000,
          importe: 472000,
        },
      },
    })
    renderApp(PATH)

    expect(await screen.findByText('USD 472', { selector: 'strong' })).toBeInTheDocument()
    expect(screen.getByText('USD 590', { selector: 's' })).toBeInTheDocument()
    expect(screen.getByText(/Cupón CUP-0001/)).toBeInTheDocument()
    expect(screen.getByText(/\$\s590\.000,00/, { selector: 's' })).toBeInTheDocument()
    expect(screen.getByText(/Mercado Pago te cobra/)).toHaveTextContent('$ 472.000,00')
  })

  it('muestra que está cargando', async () => {
    mockApi({ [ESTUDIOS]: { body: [CREADO] }, [CONDICIONES]: { body: CONDICIONES_SIN_CUPON } })
    renderApp(PATH)

    expect(screen.getByText('Cargando tus estudios…')).toBeInTheDocument()
    await screen.findByText('USD 590', { selector: 'strong' })
    expect(screen.queryByText('Cargando tus estudios…')).not.toBeInTheDocument()
  })

  it('avisa cuando no hay estudios para pagar', async () => {
    mockApi({ [ESTUDIOS]: { body: [{ ...CREADO, estado: 'Pagado' }] } })
    renderApp(PATH)

    expect(await screen.findByText('No tenés estudios para pagar con Mercado Pago.')).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Pagar con Mercado Pago' })).not.toBeInTheDocument()
  })

  it('no ofrece pagar un estudio con la cobertura de una obra social en curso', async () => {
    mockApi({
      [ESTUDIOS]: {
        body: [
          { ...CREADO, cobertura: { obra_social: 'OSDE', porcentaje: 80, estado: 'Pendiente' } },
        ],
      },
    })
    renderApp(PATH)

    expect(await screen.findByText('No tenés estudios para pagar con Mercado Pago.')).toBeVisible()
  })

  it('muestra el error al cargar los estudios y deja reintentar', async () => {
    let pedidos = 0
    mockApi({
      [ESTUDIOS]: () => {
        pedidos += 1
        return pedidos === 1
          ? { status: 503, body: { detalle: 'El servicio no responde.' } }
          : { body: [CREADO] }
      },
      [CONDICIONES]: { body: CONDICIONES_SIN_CUPON },
    })
    renderApp(PATH)
    const user = userEvent.setup()

    expect(await screen.findByRole('alert')).toHaveTextContent('El servicio no responde.')
    await user.click(screen.getByRole('button', { name: 'Reintentar' }))

    expect(await screen.findByText('USD 590', { selector: 'strong' })).toBeInTheDocument()
  })

  it('muestra el error del importe y no deja pagar', async () => {
    mockApi({
      [ESTUDIOS]: { body: [CREADO] },
      [CONDICIONES]: {
        status: 409,
        body: { detalle: 'El estudio ya está Pagado: no hay nada más para pagar.' },
      },
    })
    renderApp(PATH)

    expect(await screen.findByRole('alert')).toHaveTextContent('El estudio ya está Pagado')
    expect(screen.getByRole('button', { name: 'Pagar con Mercado Pago' })).toBeDisabled()
  })

  it('deja elegir el estudio cuando hay más de uno', async () => {
    const mock = mockApi({
      [ESTUDIOS]: { body: [CREADO, { ...CREADO, id: 2, importe_usd: 500 }] },
      [CONDICIONES]: { body: CONDICIONES_SIN_CUPON },
      'GET /presupuesto_pago/mis-estudios/2/pago-mercadopago': {
        body: { ...CONDICIONES_SIN_CUPON, estudio_id: 2, importe_usd: 500, importe: 500000 },
      },
    })
    renderApp(PATH)
    const user = userEvent.setup()

    await screen.findByText('USD 590', { selector: 'strong' })
    await user.selectOptions(screen.getByLabelText('Estudio'), '2')

    expect(await screen.findByText('USD 500', { selector: 'strong' })).toBeInTheDocument()
    expect(mock).toHaveBeenCalledWith(
      expect.stringContaining('/mis-estudios/2/pago-mercadopago'),
      expect.anything(),
    )
  })
})

/** A stand-in for the tab opened by `window.open`. */
function fakeTab() {
  return { location: { href: 'about:blank' }, close: vi.fn(), opener: 'platform' }
}

describe('Pagar con Mercado Pago: ir a pagar', () => {
  it('abre el checkout en una pestaña nueva, abierta en el clic, sin salir de la plataforma', async () => {
    const tab = fakeTab()
    const openBlank = vi.spyOn(navigation, 'openBlank').mockReturnValue(tab as unknown as Window)
    const go = vi.spyOn(navigation, 'go').mockImplementation(() => {})
    mockApi({
      [ESTUDIOS]: { body: [CREADO] },
      [CONDICIONES]: { body: CONDICIONES_SIN_CUPON },
      [CREAR]: { status: 201, body: CHECKOUT },
    })
    renderApp(PATH)
    const user = userEvent.setup()

    await user.click(await screen.findByRole('button', { name: 'Pagar con Mercado Pago' }))

    await vi.waitFor(() => expect(tab.location.href).toBe(INIT_POINT))
    expect(openBlank).toHaveBeenCalledTimes(1)
    expect(go).not.toHaveBeenCalled()
    expect(await screen.findByText(/Abrimos Mercado Pago en otra pestaña/)).toBeVisible()
    expect(screen.getByRole('button', { name: 'Pagar con Mercado Pago' })).toBeEnabled()
  })

  it('abre la pestaña antes de que responda el servidor', async () => {
    const tab = fakeTab()
    const openBlank = vi.spyOn(navigation, 'openBlank').mockReturnValue(tab as unknown as Window)
    let terminar: (respuesta: Response) => void = () => {}
    vi.stubGlobal(
      'fetch',
      vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
        const { pathname } = new URL(String(input), 'http://localhost')
        if (init?.method === 'POST' && pathname.endsWith('/pago-mercadopago')) {
          return new Promise<Response>((resolver) => {
            terminar = resolver
          })
        }
        const cuerpo = pathname.endsWith('/pago-mercadopago') ? CONDICIONES_SIN_CUPON : [CREADO]
        return Promise.resolve(new Response(JSON.stringify(cuerpo)))
      }),
    )
    renderApp(PATH)
    const user = userEvent.setup()

    await user.click(await screen.findByRole('button', { name: 'Pagar con Mercado Pago' }))

    expect(openBlank).toHaveBeenCalledTimes(1)
    expect(tab.location.href).toBe('about:blank')
    const boton = screen.getByRole('button', { name: 'Pagar con Mercado Pago' })
    expect(boton).toBeDisabled()
    expect(boton).toHaveAttribute('aria-busy', 'true')

    terminar(new Response(JSON.stringify(CHECKOUT), { status: 201 }))
    await vi.waitFor(() => expect(tab.location.href).toBe(INIT_POINT))
    vi.unstubAllGlobals()
  })

  it('si el navegador bloquea la pestaña, sigue en la misma', async () => {
    vi.spyOn(navigation, 'openBlank').mockReturnValue(null)
    const go = vi.spyOn(navigation, 'go').mockImplementation(() => {})
    mockApi({
      [ESTUDIOS]: { body: [CREADO] },
      [CONDICIONES]: { body: CONDICIONES_SIN_CUPON },
      [CREAR]: { status: 201, body: CHECKOUT },
    })
    renderApp(PATH)
    const user = userEvent.setup()

    await user.click(await screen.findByRole('button', { name: 'Pagar con Mercado Pago' }))

    await vi.waitFor(() => expect(go).toHaveBeenCalledWith(INIT_POINT))
    expect(go).toHaveBeenCalledTimes(1)
    expect(await screen.findByText('Te llevamos a Mercado Pago…')).toBeVisible()
    expect(screen.getByRole('button', { name: 'Pagar con Mercado Pago' })).toBeDisabled()
  })

  it('muestra el error, cierra la pestaña en blanco y deja volver a intentar', async () => {
    const tab = fakeTab()
    vi.spyOn(navigation, 'openBlank').mockReturnValue(tab as unknown as Window)
    const go = vi.spyOn(navigation, 'go').mockImplementation(() => {})
    mockApi({
      [ESTUDIOS]: { body: [CREADO] },
      [CONDICIONES]: { body: CONDICIONES_SIN_CUPON },
      [CREAR]: {
        status: 503,
        body: { detalle: "El módulo externo 'mercadopago' no está disponible." },
      },
    })
    renderApp(PATH)
    const user = userEvent.setup()

    await user.click(await screen.findByRole('button', { name: 'Pagar con Mercado Pago' }))

    const error = await screen.findByRole('alert')
    expect(error).toHaveTextContent(
      'Mercado Pago no está disponible en este momento. Probá de nuevo en unos minutos; no se cambió nada.',
    )
    expect(error).not.toHaveTextContent("'mercadopago'")
    expect(tab.close).toHaveBeenCalledTimes(1)
    expect(tab.location.href).toBe('about:blank')
    expect(go).not.toHaveBeenCalled()
    expect(screen.getByRole('button', { name: 'Pagar con Mercado Pago' })).toBeEnabled()
    expect(screen.queryByText(/Abrimos Mercado Pago en otra pestaña/)).not.toBeInTheDocument()
  })

  it('tiene su entrada en el menú del paciente', async () => {
    mockApi({ [ESTUDIOS]: { body: [] } })
    renderApp(PATH)

    const enlaces = await screen.findAllByRole('link', { name: 'Pagar con Mercado Pago' })
    expect(enlaces[0]).toHaveAttribute('href', '/paciente/pagar-con-mercadopago')
  })
})

describe('Pagar con Mercado Pago: "Ya pagué, consultar mi pago"', () => {
  const CONSULTAR = 'POST /presupuesto_pago/mis-estudios/1/pago-mercadopago/consultar'
  const BASE = {
    estudio_id: 1,
    estado_estudio: 'Creado',
    estado_mp: null,
    detalle_mp: null,
    importe_original_usd: null,
    importe_usd: null,
    cupon: null,
    metodo: null,
    cuotas: null,
    valor_cuota: null,
    moneda: null,
    mp_payment_id: null,
    pagado_en: null,
    paciente_avisado: false,
  }
  const APROBADO = {
    ...BASE,
    resultado: 'aprobado',
    estado_estudio: 'Pagado',
    estado_mp: 'approved',
    importe_original_usd: 590,
    importe_usd: 590,
    metodo: 'mercadopago_credit_card',
    cuotas: 3,
    valor_cuota: 196666.67,
    moneda: 'ARS',
    mp_payment_id: '1001',
    paciente_avisado: true,
  }

  function abrir(respuesta: Record<string, unknown> | (() => Record<string, unknown>)) {
    const mock = mockApi({
      [ESTUDIOS]: { body: [CREADO] },
      [CONDICIONES]: { body: CONDICIONES_SIN_CUPON },
      [CONSULTAR]: () => {
        const cuerpo = typeof respuesta === 'function' ? respuesta() : respuesta
        return { body: cuerpo }
      },
    })
    renderApp(PATH)
    return mock
  }

  const consultar = () => screen.findByRole('button', { name: 'Ya pagué, consultar mi pago' })

  it('muestra el botón secundario junto a pagar', async () => {
    abrir(APROBADO)

    expect(await consultar()).toBeEnabled()
    expect(screen.getByText(/no volviste a la plataforma/)).toBeVisible()
  })

  it('aprobado: muestra el plan de cuotas y avisa con un toast', async () => {
    const mock = abrir(APROBADO)
    const user = userEvent.setup()

    await user.click(await consultar())

    expect(await screen.findByText(/Pago aprobado\. Tu estudio 1 está Pagado/)).toBeVisible()
    expect(screen.getByText(/^3 cuotas de/)).toHaveTextContent('196.666,67')
    expect(screen.getByText('Tarjeta de crédito')).toBeVisible()
    expect(screen.getByText('1001')).toBeVisible()
    expect(screen.getByText('Pago aprobado. Registramos tu pago.')).toBeVisible()
    expect(mock).toHaveBeenCalledWith(
      expect.stringContaining('/mis-estudios/1/pago-mercadopago/consultar'),
      expect.objectContaining({ method: 'POST' }),
    )
  })

  it('pendiente: dice que no se registró nada y deja volver a consultar', async () => {
    let respuesta: Record<string, unknown> = {
      ...BASE,
      resultado: 'pendiente',
      estado_mp: 'in_process',
      mp_payment_id: '1001',
    }
    abrir(() => respuesta)
    const user = userEvent.setup()

    await user.click(await consultar())
    expect(await screen.findByText(/Tu pago está pendiente de acreditación/)).toBeVisible()
    expect(screen.getByText(/Todavía no se registró ningún pago/)).toBeVisible()

    respuesta = APROBADO
    await user.click(screen.getByRole('button', { name: 'Volver a consultar' }))
    expect(await screen.findByText(/Pago aprobado\. Tu estudio 1 está Pagado/)).toBeVisible()
  })

  it('rechazado: explica el motivo y deja reintentar el pago', async () => {
    abrir({
      ...BASE,
      resultado: 'rechazado',
      estado_mp: 'rejected',
      detalle_mp: 'cc_rejected_insufficient_amount',
      mp_payment_id: '1001',
    })
    const user = userEvent.setup()

    await user.click(await consultar())

    expect(await screen.findByText(/La tarjeta no tiene fondos suficientes/)).toBeVisible()
    // One primary action: the retry, not a second "Pagar con Mercado Pago" under it.
    expect(screen.queryByRole('button', { name: 'Pagar con Mercado Pago' })).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Reintentar el pago' }))
    expect(screen.queryByText(/La tarjeta no tiene fondos suficientes/)).not.toBeInTheDocument()
  })

  it('rechazado: "Reintentar el pago" abre el checkout directamente', async () => {
    const tab = fakeTab()
    const openBlank = vi.spyOn(navigation, 'openBlank').mockReturnValue(tab as unknown as Window)
    const mock = abrir({
      ...BASE,
      resultado: 'rechazado',
      estado_mp: 'rejected',
      detalle_mp: 'cc_rejected_insufficient_amount',
      mp_payment_id: '1001',
    })
    const crear = vi.fn()
    const original = mock.getMockImplementation()!
    mock.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === 'POST' && String(input).endsWith('/pago-mercadopago')) {
        crear()
        return new Response(JSON.stringify(CHECKOUT), { status: 201 })
      }
      return original(input, init)
    })
    const user = userEvent.setup()

    await user.click(await consultar())
    await user.click(await screen.findByRole('button', { name: 'Reintentar el pago' }))

    await vi.waitFor(() => expect(tab.location.href).toBe(INIT_POINT))
    expect(openBlank).toHaveBeenCalledTimes(1)
    expect(crear).toHaveBeenCalledTimes(1)
  })

  it('sin pago todavía: dice que no lo encontró y no es un error', async () => {
    abrir({ ...BASE, resultado: 'sin_pago' })
    const user = userEvent.setup()

    await user.click(await consultar())

    expect(await screen.findByText(/Todavía no encontramos tu pago/)).toBeVisible()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Volver a consultar' })).toBeEnabled()
    expect(screen.getByRole('button', { name: 'Pagar con Mercado Pago' })).toBeEnabled()
  })

  it('si falla la consulta muestra el error y deja reintentar sin perder nada', async () => {
    let pedidos = 0
    mockApi({
      [ESTUDIOS]: { body: [CREADO] },
      [CONDICIONES]: { body: CONDICIONES_SIN_CUPON },
      [CONSULTAR]: () => {
        pedidos += 1
        return pedidos === 1
          ? { status: 503, body: { detalle: 'No pudimos hablar con Mercado Pago.' } }
          : { body: APROBADO }
      },
    })
    renderApp(PATH)
    const user = userEvent.setup()

    await user.click(await consultar())
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'No pudimos hablar con Mercado Pago.',
    )
    expect(screen.getByRole('button', { name: 'Pagar con Mercado Pago' })).toBeEnabled()

    await user.click(screen.getByRole('button', { name: 'Reintentar la consulta' }))
    expect(await screen.findByText(/Pago aprobado\. Tu estudio 1 está Pagado/)).toBeVisible()
  })

  it('deshabilita el botón mientras consulta y no consulta dos veces', async () => {
    let terminar: (respuesta: Response) => void = () => {}
    let consultas = 0
    vi.stubGlobal(
      'fetch',
      vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
        const { pathname } = new URL(String(input), 'http://localhost')
        if (init?.method === 'POST' && pathname.endsWith('/consultar')) {
          consultas += 1
          return new Promise<Response>((resolver) => {
            terminar = resolver
          })
        }
        const cuerpo = pathname.endsWith('/pago-mercadopago') ? CONDICIONES_SIN_CUPON : [CREADO]
        return Promise.resolve(new Response(JSON.stringify(cuerpo)))
      }),
    )
    renderApp(PATH)
    const user = userEvent.setup()

    await user.click(await consultar())

    const boton = screen.getByRole('button', { name: 'Ya pagué, consultar mi pago' })
    expect(boton).toBeDisabled()
    expect(boton).toHaveAttribute('aria-busy', 'true')
    expect(screen.getByText('Consultando tu pago en Mercado Pago…')).toBeVisible()
    await user.click(boton)
    expect(consultas).toBe(1)

    terminar(new Response(JSON.stringify({ ...BASE, resultado: 'sin_pago' })))
    expect(await screen.findByText(/Todavía no encontramos tu pago/)).toBeVisible()
    expect(screen.getByRole('button', { name: 'Ya pagué, consultar mi pago' })).toBeEnabled()
  })
})

describe('Pagar con Mercado Pago: consulta automática', () => {
  const CONSULTAR = 'POST /presupuesto_pago/mis-estudios/1/pago-mercadopago/consultar'
  const BASE = {
    estudio_id: 1,
    estado_estudio: 'Creado',
    estado_mp: null,
    detalle_mp: null,
    importe_original_usd: null,
    importe_usd: null,
    cupon: null,
    metodo: null,
    cuotas: null,
    valor_cuota: null,
    moneda: null,
    mp_payment_id: null,
    pagado_en: null,
    paciente_avisado: false,
  }
  const APROBADO = {
    ...BASE,
    resultado: 'aprobado',
    estado_estudio: 'Pagado',
    estado_mp: 'approved',
    importe_original_usd: 590,
    importe_usd: 590,
    metodo: 'mercadopago_credit_card',
    cuotas: 3,
    valor_cuota: 196666.67,
    moneda: 'ARS',
    mp_payment_id: '1001',
    paciente_avisado: true,
  }

  async function pagarEnOtraPestana(consultas: () => Record<string, unknown>) {
    const tab = fakeTab()
    vi.spyOn(navigation, 'openBlank').mockReturnValue(tab as unknown as Window)
    const mock = mockApi({
      [ESTUDIOS]: { body: [CREADO] },
      [CONDICIONES]: { body: CONDICIONES_SIN_CUPON },
      [CREAR]: { status: 201, body: CHECKOUT },
      [CONSULTAR]: () => ({ body: consultas() }),
    })
    renderApp(PATH)
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Pagar con Mercado Pago' }))
    await screen.findByText(/Abrimos Mercado Pago en otra pestaña/)
    const llamadas = () =>
      mock.mock.calls.filter(([url]) => String(url).endsWith('/consultar')).length
    return { user, llamadas }
  }

  const volverAlTab = () => window.dispatchEvent(new Event('focus'))

  it('no consulta nada hasta que se abre el checkout', async () => {
    const mock = mockApi({
      [ESTUDIOS]: { body: [CREADO] },
      [CONDICIONES]: { body: CONDICIONES_SIN_CUPON },
    })
    renderApp(PATH)
    await screen.findByRole('button', { name: 'Pagar con Mercado Pago' })

    volverAlTab()
    await new Promise((r) => setTimeout(r, 600))

    expect(mock.mock.calls.filter(([url]) => String(url).endsWith('/consultar'))).toHaveLength(0)
  })

  it('al volver a esta pestaña consulta el pago y muestra la aprobación una sola vez', async () => {
    const { user, llamadas } = await pagarEnOtraPestana(() => APROBADO)

    volverAlTab()
    volverAlTab()
    expect(await screen.findByText(/Pago aprobado\. Tu estudio 1 está Pagado/)).toBeVisible()
    // The two events of the burst made a single lookup.
    expect(llamadas()).toBe(1)

    // The manual button gives the same result without a second toast.
    await user.click(screen.getByRole('button', { name: 'Ya pagué, consultar mi pago' }))
    await vi.waitFor(() => expect(llamadas()).toBe(2))
    expect(screen.getAllByText('Pago aprobado. Registramos tu pago.')).toHaveLength(1)
  })

  it('sigue consultando mientras el pago está pendiente y para al aprobarse', async () => {
    let respuesta: Record<string, unknown> = { ...BASE, resultado: 'pendiente' }
    const { llamadas } = await pagarEnOtraPestana(() => respuesta)

    volverAlTab()
    expect(await screen.findByText(/Tu pago está pendiente de acreditación/)).toBeVisible()
    expect(llamadas()).toBe(1)

    respuesta = APROBADO
    await new Promise((r) => setTimeout(r, 450))
    volverAlTab()
    expect(await screen.findByText(/Pago aprobado\. Tu estudio 1 está Pagado/)).toBeVisible()
    const total = llamadas()

    volverAlTab()
    await new Promise((r) => setTimeout(r, 600))
    expect(llamadas()).toBe(total)
  })

  it('al rechazarse deja de consultar', async () => {
    const { llamadas } = await pagarEnOtraPestana(() => ({
      ...BASE,
      resultado: 'rechazado',
      estado_mp: 'rejected',
      detalle_mp: 'cc_rejected_insufficient_amount',
    }))

    volverAlTab()
    expect(await screen.findByText(/La tarjeta no tiene fondos suficientes/)).toBeVisible()
    const total = llamadas()

    volverAlTab()
    await new Promise((r) => setTimeout(r, 600))
    expect(llamadas()).toBe(total)
  })
})
