import { screen, within, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { mockApi, queriesTo, renderApp, renderWithQuery, startTestSession } from '../../test-utils'
import type {
  BottlenecksData,
  CashData,
  DebtsData,
  PaymentDelaysData,
  TimesData,
} from '../../lib/dashboard'
import TableroPantalla from './TableroPantalla'

const DAY = 86400
const TIMES = 'GET /tablero/tiempos'
const BOTTLENECKS = 'GET /tablero/cuellos-de-botella'
const CASH = 'GET /tablero/caja'
const DELAYS = 'GET /tablero/retrasos-de-pago'
const DEBTS = 'GET /tablero/deudas'

const times: TimesData = {
  by_state: [
    { state: 'Creado', mean_seconds: 2 * DAY, stays: 2 },
    { state: 'EnViajeACorea', mean_seconds: 31 * DAY, stays: 1 },
  ],
  monthly_by_state: [],
  request_to_result_monthly: [
    { month: '2026-10', mean_seconds: 40 * DAY, studies: 2 },
    { month: '2026-11', mean_seconds: 50 * DAY, studies: 1 },
  ],
  request_to_result: { mean_seconds: 43.3 * DAY, studies: 3 },
  notes: ['Tiempo corrido de calendario: cuentan fines de semana y feriados.'],
}
const bottlenecks: BottlenecksData = {
  stuck_now: [
    {
      state: 'Creado',
      total: 3,
      buckets: [
        { label: '0 a 3 días', count: 1 },
        { label: '4 a 7 días', count: 0 },
        { label: '8 a 14 días', count: 1 },
        { label: 'Más de 14 días', count: 1 },
      ],
      oldest_days: 20,
    },
  ],
  without_date: 2,
  slowest_states: [],
  notes: ['Los estudios detenidos son los de hoy y no dependen del rango de fechas.'],
}
const cash: CashData = {
  monthly: [
    { month: '2026-10', collected_usd: 500, discount_usd: 0, payments: 1 },
    { month: '2026-11', collected_usd: 400, discount_usd: 100, payments: 1 },
  ],
  collected_usd: 900,
  discount_usd: 100,
  reference_ars: {
    amount_ars: 900000,
    usd_rate: 1000,
    label: 'Referencia al tipo de cambio configurado hoy. No se suma a los USD.',
  },
  invoiced_to_insurers: [
    { insurer: 'OSDE', invoiced_usd: 900, studies: 2 },
    { insurer: 'Swiss Medical', invoiced_usd: 200, studies: 1 },
  ],
  notes: ['Facturado a obra social es lo que se registró al autorizar cada estudio.'],
}
const delays: PaymentDelaysData = {
  threshold_days: 7,
  overdue: [{ study_id: 3, patient: 'Beto Ruiz', balance_usd: 500, days_waiting: 20 }],
  overdue_balance_usd: 500,
  pending_authorizations: [
    { study_id: 5, patient: 'Ana Gómez', insurer: 'OSDE', days_waiting: 9 },
    { study_id: 9, patient: 'Sin Fecha', insurer: 'Galeno', days_waiting: null },
  ],
  notes: ['Importes en USD, con el cupón que el paciente aplicó.'],
}
const debts: DebtsData = {
  by_patient: [{ patient: 'Beto Ruiz', studies: 2, balance_usd: 1100, oldest_days: 20 }],
  total_balance_usd: 1100,
  invoiced_to_insurers: [],
  notes: ['Saldo por paciente: estudios con presupuesto emitido y sin pagar, en USD.'],
}

const EMPTY_TIMES: TimesData = {
  ...times,
  by_state: [],
  request_to_result_monthly: [],
  request_to_result: { mean_seconds: null, studies: 0 },
}
const EMPTY_CASH: CashData = {
  ...cash,
  monthly: [],
  collected_usd: 0,
  discount_usd: 0,
  reference_ars: null,
  invoiced_to_insurers: [],
}

const all = () => ({
  [TIMES]: { body: times },
  [BOTTLENECKS]: { body: bottlenecks },
  [CASH]: { body: cash },
  [DELAYS]: { body: delays },
  [DEBTS]: { body: debts },
})

const section = (name: string) => screen.getByRole('region', { name })

beforeEach(() => {
  localStorage.clear()
  sessionStorage.clear()
  startTestSession('gerente_medico')
})
afterEach(() => vi.unstubAllGlobals())

describe('TableroPantalla: the data', () => {
  it('shows the five indicators with what the API answered', async () => {
    mockApi(all())
    renderWithQuery(<TableroPantalla />)

    expect(await screen.findByRole('heading', { name: 'Tablero de gerencia' })).toBeInTheDocument()
    for (const name of ['Tiempos', 'Cuellos de botella', 'Caja', 'Retrasos de pago', 'Deudas']) {
      expect(await screen.findByRole('heading', { level: 2, name })).toBeInTheDocument()
    }
    const times = await within(section('Tiempos')).findByText('43,3 días')
    expect(times).toBeInTheDocument()
    expect(within(section('Tiempos')).getAllByText('En viaje a Corea').length).toBeGreaterThan(0)
    expect(await within(section('Caja')).findByText('USD 900')).toBeInTheDocument()
    expect(within(section('Deudas')).getAllByText('USD 1.100').length).toBeGreaterThan(0)
  })

  it('gives every chart a title that says what to decide and a label for screen readers', async () => {
    mockApi(all())
    renderWithQuery(<TableroPantalla />)

    for (const title of [
      /¿El tiempo hasta el resultado mejora o empeora\?/,
      /¿En qué etapa conviene intervenir primero\?/,
      /¿Qué estudios necesitan atención hoy\?/,
      /¿Cuánto se cobró y cuánto se resignó en descuentos\?/,
      /¿A qué obras sociales hay que reclamarles\?/,
      /¿Quiénes concentran el saldo a cobrar\?/,
    ]) {
      expect(await screen.findByRole('heading', { level: 3, name: title })).toBeInTheDocument()
    }
    expect(
      screen.getByRole('img', {
        name: /Tiempo medio de la solicitud al resultado en días, mes por mes/,
      }),
    ).toBeInTheDocument()
    expect(screen.getByRole('img', { name: /Estudios en curso por estado/ })).toBeInTheDocument()
  })

  it('keeps the money in USD and shows the ARS only as a labelled reference', async () => {
    mockApi(all())
    renderWithQuery(<TableroPantalla />)

    const caja = await screen.findByRole('region', { name: 'Caja' })
    expect(await within(caja).findByText(/Referencia: ARS 900.000/)).toHaveTextContent(
      'Referencia al tipo de cambio configurado hoy. No se suma a los USD.',
    )
    expect(within(caja).getByText('USD 900')).toBeInTheDocument()
    expect(within(caja).queryByText('USD 900.900')).toBeNull()
  })

  it('says that what is invoiced to an obra social is not what was collected', async () => {
    mockApi(all())
    renderWithQuery(<TableroPantalla />)

    const note = await screen.findByRole('note')
    expect(note).toHaveTextContent(
      'Es lo facturado, no lo cobrado: no se sabe si la obra social pagó.',
    )
    expect(
      screen.getByRole('img', {
        name: /Facturado a cada obra social en USD.*No se sabe si la obra social pagó/,
      }),
    ).toBeInTheDocument()
  })

  it('shows the notes of the API under each indicator', async () => {
    mockApi(all())
    renderWithQuery(<TableroPantalla />)

    expect(
      await screen.findByText('Tiempo corrido de calendario: cuentan fines de semana y feriados.'),
    ).toBeInTheDocument()
    expect(
      screen.getByText('Los estudios detenidos son los de hoy y no dependen del rango de fechas.'),
    ).toBeInTheDocument()
  })

  it('lists the studies without paying and the authorizations that wait, with no date if unknown', async () => {
    mockApi(all())
    renderWithQuery(<TableroPantalla />)

    const delaysSection = await screen.findByRole('region', { name: 'Retrasos de pago' })
    const overdue = await within(delaysSection).findByRole('table', {
      name: 'Estudios con presupuesto sin pagar',
    })
    expect(within(overdue).getByRole('cell', { name: 'Beto Ruiz' })).toBeInTheDocument()
    expect(within(overdue).getByRole('cell', { name: '20' })).toBeInTheDocument()
    const waiting = within(delaysSection).getByRole('table', {
      name: 'Autorizaciones de obra social pendientes',
    })
    expect(within(waiting).getByRole('cell', { name: 'Sin fecha' })).toBeInTheDocument()
  })

  it('tells how many studies have no date for their last change', async () => {
    mockApi(all())
    renderWithQuery(<TableroPantalla />)

    expect(await screen.findByText(/2 estudios sin fecha del último cambio/)).toBeInTheDocument()
  })
})

describe('TableroPantalla: loading, error and empty', () => {
  it('shows a loading state for each indicator until its data arrives', async () => {
    mockApi(all())
    renderWithQuery(<TableroPantalla />)

    expect(screen.getAllByRole('status').length).toBe(5)
    await screen.findByText('43,3 días')
    await waitFor(() => expect(screen.queryAllByRole('status')).toHaveLength(0))
  })

  it('shows the error of one indicator with a retry and keeps the others', async () => {
    let tries = 0
    const mock = mockApi({
      ...all(),
      [CASH]: () => {
        tries += 1
        return tries === 1
          ? { status: 503, body: { detalle: 'No se pudo leer el registro financiero.' } }
          : { body: cash }
      },
    })
    const user = userEvent.setup()
    renderWithQuery(<TableroPantalla />)

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('No se pudo leer el registro financiero.')
    expect(await screen.findByText('43,3 días')).toBeInTheDocument()

    await user.click(within(alert).getByRole('button', { name: 'Reintentar' }))

    expect(await screen.findByText('USD 900')).toBeInTheDocument()
    expect(screen.queryByRole('alert')).toBeNull()
    expect(queriesTo(mock, CASH)).toHaveLength(2)
  })

  it('says what is missing when there is not enough data, indicator by indicator', async () => {
    mockApi({
      [TIMES]: { body: EMPTY_TIMES },
      [BOTTLENECKS]: { body: { ...bottlenecks, stuck_now: [], without_date: 0 } },
      [CASH]: { body: EMPTY_CASH },
      [DELAYS]: { body: { ...delays, overdue: [], pending_authorizations: [] } },
      [DEBTS]: { body: { ...debts, by_patient: [], total_balance_usd: 0 } },
    })
    renderWithQuery(<TableroPantalla />)

    expect(await screen.findByText(/no se pueden calcular tiempos/)).toBeInTheDocument()
    expect(screen.getByText(/No hay estudios en curso/)).toBeInTheDocument()
    expect(screen.getByText('No hay pagos registrados en este período.')).toBeInTheDocument()
    expect(screen.getByText('Ningún estudio lleva 7 días o más sin pagar.')).toBeInTheDocument()
    expect(screen.getByText('Ningún paciente tiene saldo pendiente hoy.')).toBeInTheDocument()
    // no chart is drawn with nothing to draw
    expect(screen.queryAllByRole('img')).toHaveLength(0)
  })

  it('says it when the time to result can not be calculated but the states can', async () => {
    mockApi({
      ...all(),
      [TIMES]: {
        body: {
          ...times,
          request_to_result_monthly: [],
          request_to_result: { mean_seconds: null, studies: 0 },
        },
      },
    })
    renderWithQuery(<TableroPantalla />)

    expect(await screen.findByText('Sin datos')).toBeInTheDocument()
    expect(screen.getByText('Ningún estudio llegó al resultado en el período.')).toBeInTheDocument()
  })
})

describe('TableroPantalla: the filters', () => {
  it('sends the range to the indicators that use it and not to the ones of today', async () => {
    const mock = mockApi(all())
    const user = userEvent.setup()
    renderWithQuery(<TableroPantalla />)
    await screen.findByText('43,3 días')

    await user.type(screen.getByLabelText('Desde'), '2026-11-01')
    await user.type(screen.getByLabelText('Hasta'), '2026-11-30')

    await waitFor(() => {
      for (const key of [TIMES, BOTTLENECKS, CASH, DEBTS]) {
        const last = queriesTo(mock, key).at(-1)!
        expect([last.get('desde'), last.get('hasta')]).toEqual(['2026-11-01', '2026-11-30'])
      }
    })
    for (const query of queriesTo(mock, DELAYS)) {
      expect(query.get('desde')).toBeNull()
      expect(query.get('dias')).toBe('7')
    }
  })

  it('does not ask for a range that ends before it starts and says why', async () => {
    const mock = mockApi(all())
    const user = userEvent.setup()
    renderWithQuery(<TableroPantalla />)
    await screen.findByText('43,3 días')
    const before = queriesTo(mock, CASH).length

    await user.type(screen.getByLabelText('Hasta'), '2026-10-01')
    await user.type(screen.getByLabelText('Desde'), '2026-11-01')

    expect(
      await screen.findByText('La fecha desde no puede ser posterior a la fecha hasta.'),
    ).toBeInTheDocument()
    expect(screen.getByLabelText('Hasta')).toBeInvalid()
    expect(queriesTo(mock, CASH).filter((q) => q.get('desde') === '2026-11-01')).toHaveLength(0)
    expect(queriesTo(mock, CASH).length).toBeLessThanOrEqual(before + 1)
  })

  it('removes the filter and asks again without dates', async () => {
    const mock = mockApi(all())
    const user = userEvent.setup()
    renderWithQuery(<TableroPantalla />)
    await screen.findByText('43,3 días')
    expect(screen.getByRole('button', { name: 'Quitar el filtro' })).toBeDisabled()

    await user.type(screen.getByLabelText('Desde'), '2026-11-01')
    await user.click(screen.getByRole('button', { name: 'Quitar el filtro' }))

    expect(screen.getByLabelText('Desde')).toHaveValue('')
    await waitFor(() => {
      const last = queriesTo(mock, TIMES).at(-1)!
      expect(last.get('desde')).toBeNull()
    })
  })

  it('asks for the threshold of the payment delays and refuses a wrong one', async () => {
    const mock = mockApi(all())
    const user = userEvent.setup()
    renderWithQuery(<TableroPantalla />)
    await screen.findByText('43,3 días')

    const field = screen.getByLabelText('Días sin pagar (mínimo)')
    await user.clear(field)
    await user.type(field, '15')
    await waitFor(() => expect(queriesTo(mock, DELAYS).at(-1)!.get('dias')).toBe('15'))

    const asked = queriesTo(mock, DELAYS).length
    await user.clear(field)
    await user.type(field, '99999')
    expect(await screen.findByText('Ingresá un número de días entre 0 y 3650.')).toBeInTheDocument()
    expect(
      queriesTo(mock, DELAYS)
        .slice(asked)
        .map((q) => q.get('dias')),
    ).not.toContain('99999')
  })
})

describe('TableroPantalla: who reaches it', () => {
  it.each(['gerente_medico', 'administrador_general'] as const)(
    'is in the menu of the %s and opens',
    async (rol) => {
      startTestSession(rol)
      mockApi(all())
      renderApp(`/${rol}/tablero`)

      expect(
        await screen.findByRole('heading', { name: 'Tablero de gerencia' }),
      ).toBeInTheDocument()
      const menu = within(screen.getAllByRole('navigation', { name: 'Principal' })[0])
      expect(menu.getByRole('link', { name: 'Tablero de gerencia' })).toBeInTheDocument()
    },
  )

  it.each(['paciente', 'medico_tratante', 'administrativo_laboratorio'] as const)(
    'is not in the menu of the %s',
    async (rol) => {
      startTestSession(rol)
      mockApi({})
      renderApp('/')

      const menu = within((await screen.findAllByRole('navigation', { name: 'Principal' }))[0])
      expect(menu.queryByRole('link', { name: 'Tablero de gerencia' })).toBeNull()
    },
  )
})
