import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
} from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import {
  afterEach,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from 'vitest'
import {
  mockApi,
  queriesTo,
  startTestSession,
} from '../../test-utils'
import {
  formatLogisticsDateTime,
  getOperationalDate,
  type DailyRoute,
  type RouteStop,
} from '../../lib/logistics'
import DailyRoutePage from './DailyRoutePage'

const ROUTE_ENDPOINT = 'GET /logistics/daily-route'
const PREVIOUS_DATE = '2026-11-24'
const PICKUP_TIME = '2026-12-03T15:30:00Z'
const EXTRACTION_TIME = '2026-12-03T14:00:00Z'

const FIRST_STOP: RouteStop = {
  laboratory_id: 1,
  laboratory: 'Laboratorio Norte',
  address: 'Calle 10 N.º 100',
  province: 'Buenos Aires',
  position: 1,
  latitude: -34.92145,
  longitude: -57.95453,
  picked_up_at: null,
  samples: [
    {
      sample_id: 10,
      study_id: 20,
      volume_ml: 3.5,
      taken_at: EXTRACTION_TIME,
    },
  ],
}

const SECOND_STOP: RouteStop = {
  laboratory_id: 2,
  laboratory: 'Laboratorio Sur',
  address: 'Calle 20 N.º 200',
  province: 'Buenos Aires',
  position: 2,
  latitude: -34.93145,
  longitude: -57.96453,
  picked_up_at: null,
  samples: [
    {
      sample_id: 11,
      study_id: 21,
      volume_ml: 4,
      taken_at: EXTRACTION_TIME,
    },
  ],
}

function createRoute(
  overrides: Partial<DailyRoute> = {},
): DailyRoute {
  return {
    id: 1,
    date: getOperationalDate(),
    province: 'Buenos Aires',
    arrived_at: null,
    stops: [FIRST_STOP, SECOND_STOP],
    ...overrides,
  }
}

function jsonResponse(
  body: unknown,
  status = 200,
): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      'Content-Type': 'application/json',
    },
  })
}

function renderPage() {
  return render(<DailyRoutePage />)
}

async function waitForRoute() {
  await screen.findByText('1. Laboratorio Norte')
}

beforeEach(() => {
  localStorage.clear()
  sessionStorage.clear()
  startTestSession('transportista')
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('DailyRoutePage', () => {
  it('requests the current Argentine operational date', async () => {
    const mock = mockApi({
      [ROUTE_ENDPOINT]: {
        body: createRoute(),
      },
    })

    renderPage()
    await waitForRoute()

    expect(screen.getByLabelText('Fecha')).toHaveValue(
      getOperationalDate(),
    )

    expect(
      queriesTo(mock, ROUTE_ENDPOINT).map(
        (query) => query.get('date'),
      ),
    ).toEqual([getOperationalDate()])
  })

  it('shows the loading indicator while requesting the route', async () => {
    mockApi({
      [ROUTE_ENDPOINT]: {
        body: createRoute(),
      },
    })

    renderPage()

    expect(
      screen.getByText('Cargando recorrido...'),
    ).toBeInTheDocument()

    await waitForRoute()

    expect(
      screen.queryByText('Cargando recorrido...'),
    ).not.toBeInTheDocument()
  })

  it('displays the assigned daily route', async () => {
    mockApi({
      [ROUTE_ENDPOINT]: {
        body: createRoute(),
      },
    })

    renderPage()
    await waitForRoute()

    expect(
      screen.getByText('2. Laboratorio Sur'),
    ).toBeInTheDocument()

    expect(
      screen.getByText('Calle 10 N.º 100, Buenos Aires'),
    ).toBeInTheDocument()

    expect(
      screen.getByText('Calle 20 N.º 200, Buenos Aires'),
    ).toBeInTheDocument()
  })

  it('displays stops in their assigned order', async () => {
    mockApi({
      [ROUTE_ENDPOINT]: {
        body: createRoute({
          stops: [SECOND_STOP, FIRST_STOP],
        }),
      },
    })

    renderPage()
    await waitForRoute()

    const first = screen.getByText('1. Laboratorio Norte')
    const second = screen.getByText('2. Laboratorio Sur')

    expect(
      first.compareDocumentPosition(second) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()
  })

  it('displays the samples assigned to each laboratory', async () => {
    mockApi({
      [ROUTE_ENDPOINT]: {
        body: createRoute(),
      },
    })

    renderPage()
    await waitForRoute()

    expect(screen.getByText('Muestra #10')).toBeInTheDocument()
    expect(screen.getByText('Muestra #11')).toBeInTheDocument()

    expect(screen.getByText('Estudio #20')).toBeInTheDocument()
    expect(screen.getByText('Estudio #21')).toBeInTheDocument()

    expect(screen.getByText('Volumen: 3.5 ml')).toBeInTheDocument()
    expect(screen.getByText('Volumen: 4 ml')).toBeInTheDocument()

    expect(
      screen.getAllByText(
        `Extracción: ${formatLogisticsDateTime(EXTRACTION_TIME)}`,
      ),
    ).toHaveLength(2)
  })

  it('displays the total number of stops and samples', async () => {
    mockApi({
      [ROUTE_ENDPOINT]: {
        body: createRoute(),
      },
    })

    renderPage()
    await waitForRoute()

    expect(
      screen.getByText('Provincia: Buenos Aires · 2 paradas · 2 muestras'),
    ).toBeInTheDocument()
  })

  it('distinguishes completed and pending pickups', async () => {
    mockApi({
      [ROUTE_ENDPOINT]: {
        body: createRoute({
          stops: [
            {
              ...FIRST_STOP,
              picked_up_at: PICKUP_TIME,
            },
            SECOND_STOP,
          ],
        }),
      },
    })

    renderPage()
    await waitForRoute()

    expect(screen.getByText('Completado')).toBeInTheDocument()
    expect(screen.getByText('Sin recolectar')).toBeInTheDocument()
  })

  it('displays the registered pickup timestamp', async () => {
    mockApi({
      [ROUTE_ENDPOINT]: {
        body: createRoute({
          stops: [
            {
              ...FIRST_STOP,
              picked_up_at: PICKUP_TIME,
            },
          ],
        }),
      },
    })

    renderPage()
    await waitForRoute()

    expect(
      screen.getByText(
        `Retiro registrado: ${formatLogisticsDateTime(PICKUP_TIME)}`,
      ),
    ).toBeInTheDocument()
  })

  it('displays a route delivered to the central laboratory', async () => {
    mockApi({
      [ROUTE_ENDPOINT]: {
        body: createRoute({
          arrived_at: PICKUP_TIME,
          stops: [
            {
              ...FIRST_STOP,
              picked_up_at: PICKUP_TIME,
            },
          ],
        }),
      },
    })

    renderPage()
    await waitForRoute()

    expect(
      screen.getByText(
        /Recorrido entregado en el laboratorio central/,
      ),
    ).toBeInTheDocument()

    expect(
      screen.getByText(
        /Fecha y hora de entrega:/,
      ),
    ).toHaveTextContent(
      formatLogisticsDateTime(PICKUP_TIME),
    )
  })

  it('displays an assigned route without pending samples', async () => {
    mockApi({
      [ROUTE_ENDPOINT]: {
        body: createRoute({
          stops: [],
        }),
      },
    })

    renderPage()

    expect(
      await screen.findByText(
        'No hay muestras pendientes de retiro para esta fecha.',
      ),
    ).toBeInTheDocument()
  })

  it('displays the absence of an assigned route', async () => {
    mockApi({
      [ROUTE_ENDPOINT]: {
        body: createRoute({
          id: null,
          province: null,
          stops: [],
        }),
      },
    })

    renderPage()

    expect(
      await screen.findByText(
        'No tenés un recorrido asignado para esta fecha.',
      ),
    ).toBeInTheDocument()
  })

  it('requests another date when the selected date changes', async () => {
    const mock = mockApi({
      [ROUTE_ENDPOINT]: (url) => ({
        body: createRoute({
          date: url.searchParams.get('date')!,
        }),
      }),
    })

    renderPage()
    await waitForRoute()

    fireEvent.change(screen.getByLabelText('Fecha'), {
      target: {
        value: PREVIOUS_DATE,
      },
    })

    await waitForRoute()

    expect(
      queriesTo(mock, ROUTE_ENDPOINT).map(
        (query) => query.get('date'),
      ),
    ).toEqual([
      getOperationalDate(),
      PREVIOUS_DATE,
    ])
  })

  it('does not request a route when the date is empty', async () => {
    const mock = mockApi({
      [ROUTE_ENDPOINT]: {
        body: createRoute(),
      },
    })

    renderPage()
    await waitForRoute()

    fireEvent.change(screen.getByLabelText('Fecha'), {
      target: {
        value: '',
      },
    })

    expect(
      screen.getByText(
        'Seleccioná una fecha para consultar el recorrido.',
      ),
    ).toBeInTheDocument()

    expect(
      screen.getByRole('button', {
        name: 'Actualizar recorrido',
      }),
    ).toBeDisabled()

    expect(
      queriesTo(mock, ROUTE_ENDPOINT),
    ).toHaveLength(1)
  })

  it('allows refreshing the assigned route', async () => {
    let requests = 0

    const mock = mockApi({
      [ROUTE_ENDPOINT]: () => {
        requests += 1

        return {
          body: createRoute({
            stops:
              requests === 1
                ? [FIRST_STOP]
                : [FIRST_STOP, SECOND_STOP],
          }),
        }
      },
    })

    const user = userEvent.setup()

    renderPage()
    await waitForRoute()

    expect(
      screen.queryByText('2. Laboratorio Sur'),
    ).not.toBeInTheDocument()

    await user.click(
      screen.getByRole('button', {
        name: 'Actualizar recorrido',
      }),
    )

    expect(
      await screen.findByText('2. Laboratorio Sur'),
    ).toBeInTheDocument()

    expect(
      queriesTo(mock, ROUTE_ENDPOINT),
    ).toHaveLength(2)
  })

  it('displays a business error returned by the backend', async () => {
    mockApi({
      [ROUTE_ENDPOINT]: {
        status: 403,
        body: {
          detalle: 'El transportista no está autorizado.',
        },
      },
    })

    renderPage()

    expect(
      await screen.findByRole('alert'),
    ).toHaveTextContent(
      'El transportista no está autorizado.',
    )
  })

  it('allows recovering from a failed route request', async () => {
    let requests = 0

    mockApi({
      [ROUTE_ENDPOINT]: () => {
        requests += 1

        return requests === 1
          ? {
              status: 503,
              body: {
                detalle: 'Internal service error',
              },
            }
          : {
              body: createRoute(),
            }
      },
    })

    const user = userEvent.setup()

    renderPage()

    expect(
      await screen.findByRole('alert'),
    ).toHaveTextContent(
      'No se pudo completar la operación.',
    )

    await user.click(
      screen.getByRole('button', {
        name: 'Actualizar recorrido',
      }),
    )

    await waitForRoute()

    expect(
      screen.queryByRole('alert'),
    ).not.toBeInTheDocument()

    expect(requests).toBe(2)
  })

  it('ignores responses belonging to a previously selected date', async () => {
    const initialDate = getOperationalDate()

    let resolveInitialRequest:
      | ((response: Response) => void)
      | undefined

    const fetchMock = vi.fn(
      (input: RequestInfo | URL, _init?: RequestInit) => {
        const url = new URL(String(input), 'http://localhost')
        const date = url.searchParams.get('date')

        if (date === initialDate) {
          return new Promise<Response>((resolve) => {
            resolveInitialRequest = resolve
          })
        }

        return Promise.resolve(
          jsonResponse(
            createRoute({
              date: PREVIOUS_DATE,
              stops: [SECOND_STOP],
            }),
          ),
        )
      },
    )

    vi.stubGlobal('fetch', fetchMock)

    renderPage()

    await waitFor(() => {
      expect(resolveInitialRequest).toBeDefined()
    })

    fireEvent.change(screen.getByLabelText('Fecha'), {
      target: {
        value: PREVIOUS_DATE,
      },
    })

    expect(
      await screen.findByText('2. Laboratorio Sur'),
    ).toBeInTheDocument()

    await act(async () => {
      resolveInitialRequest!(
        jsonResponse(
          createRoute({
            date: initialDate,
            stops: [FIRST_STOP],
          }),
        ),
      )
    })

    expect(
      screen.queryByText('1. Laboratorio Norte'),
    ).not.toBeInTheDocument()

    expect(
      screen.getByText('2. Laboratorio Sur'),
    ).toBeInTheDocument()

    expect(screen.getByLabelText('Fecha')).toHaveValue(
      PREVIOUS_DATE,
    )

    expect(fetchMock.mock.calls[0][1]?.signal?.aborted).toBe(true)
  })
})