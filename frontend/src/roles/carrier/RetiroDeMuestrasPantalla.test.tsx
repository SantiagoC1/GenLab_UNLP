import {
  act,
  render,
  screen,
  waitFor,
  within,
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
  type PickupResponse,
  type RouteStop,
} from '../../lib/logistics'
import RetiroDeMuestrasPantalla from './RetiroDeMuestrasPantalla'

const ROUTE_ENDPOINT = 'GET /logistics/daily-route'
const PICKUP_ENDPOINT =
  'POST /logistics/daily-route/stops/1/pickup'

const PICKUP_TIME = '2026-12-03T15:30:00Z'
const EXTRACTION_TIME = '2026-12-03T14:00:00Z'
const PREVIOUS_DATE = '2026-11-24'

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

const COMPLETED_FIRST_STOP: RouteStop = {
  ...FIRST_STOP,
  picked_up_at: PICKUP_TIME,
}

const COMPLETED_SECOND_STOP: RouteStop = {
  ...SECOND_STOP,
  picked_up_at: PICKUP_TIME,
}

const PICKUP_CONFIRMATION: PickupResponse = {
  laboratory_id: 1,
  picked_up_at: PICKUP_TIME,
  status: 'Completed',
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
  return render(<RetiroDeMuestrasPantalla />)
}

function getStopCard(
  laboratory: string,
): HTMLElement {
  const heading = screen.getByRole('heading', {
    name: laboratory,
  })

  const card = heading.closest('li')

  if (!card) {
    throw new Error('Laboratory stop card not found')
  }

  return card
}

function getFirstPickupButton() {
  return within(
    getStopCard('1. Laboratorio Norte'),
  ).getByRole('button', {
    name: 'Confirmar retiro',
  })
}

function getSecondPickupButton() {
  return within(
    getStopCard('2. Laboratorio Sur'),
  ).getByRole('button', {
    name: 'Confirmar retiro',
  })
}

async function waitForRoute() {
  await screen.findByRole('heading', {
    name: '1. Laboratorio Norte',
  })
}

async function openConfirmation(
  user: ReturnType<typeof userEvent.setup>,
) {
  await waitForRoute()
  await user.click(getFirstPickupButton())

  return screen.findByRole('dialog', {
    name: 'Confirmar retiro de muestras',
  })
}

async function confirmPickup(
  user: ReturnType<typeof userEvent.setup>,
) {
  const dialog = await openConfirmation(user)

  await user.click(
    within(dialog).getByRole('button', {
      name: 'Confirmar retiro',
    }),
  )
}

async function waitForConfirmationToClose() {
  await waitFor(() => {
    expect(
      screen.queryByRole('dialog', {
        name: 'Confirmar retiro de muestras',
      }),
    ).not.toBeInTheDocument()
  })
}

function mockSuccessfulPickup(
  updatedRoute = createRoute({
    stops: [
      COMPLETED_FIRST_STOP,
      SECOND_STOP,
    ],
  }),
) {
  let currentRoute = createRoute()

  return mockApi({
    [ROUTE_ENDPOINT]: () => ({
      body: currentRoute,
    }),

    [PICKUP_ENDPOINT]: () => {
      currentRoute = updatedRoute

      return {
        body: PICKUP_CONFIRMATION,
      }
    },
  })
}

const originalShowModalDescriptor = Object.getOwnPropertyDescriptor(
  HTMLDialogElement.prototype,
  'showModal',
)

const originalCloseDescriptor = Object.getOwnPropertyDescriptor(
  HTMLDialogElement.prototype,
  'close',
)

beforeEach(() => {
  localStorage.clear()
  sessionStorage.clear()
  startTestSession('transportista')

  Object.defineProperty(
    HTMLDialogElement.prototype,
    'showModal',
    {
      configurable: true,
      writable: true,
      value: function (this: HTMLDialogElement) {
        this.setAttribute('open', '')
      },
    },
  )

  Object.defineProperty(
    HTMLDialogElement.prototype,
    'close',
    {
      configurable: true,
      writable: true,
      value: function (this: HTMLDialogElement) {
        this.removeAttribute('open')
      },
    },
  )
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()

  if (originalShowModalDescriptor) {
    Object.defineProperty(
      HTMLDialogElement.prototype,
      'showModal',
      originalShowModalDescriptor,
    )
  } else {
    Reflect.deleteProperty(
      HTMLDialogElement.prototype,
      'showModal',
    )
  }

  if (originalCloseDescriptor) {
    Object.defineProperty(
      HTMLDialogElement.prototype,
      'close',
      originalCloseDescriptor,
    )
  } else {
    Reflect.deleteProperty(
      HTMLDialogElement.prototype,
      'close',
    )
  }
})

describe('RetiroDeMuestrasPantalla', () => {
  it('requests the route for the current operational date', async () => {
    const mock = mockApi({
      [ROUTE_ENDPOINT]: {
        body: createRoute(),
      },
    })

    renderPage()
    await waitForRoute()

    expect(
      queriesTo(mock, ROUTE_ENDPOINT).map(
        (query) => query.get('date'),
      ),
    ).toEqual([getOperationalDate()])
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

    const first = getStopCard('1. Laboratorio Norte')
    const second = getStopCard('2. Laboratorio Sur')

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

    const first = within(
      getStopCard('1. Laboratorio Norte'),
    )

    const second = within(
      getStopCard('2. Laboratorio Sur'),
    )

    expect(first.getByText('Muestra #10')).toBeInTheDocument()
    expect(first.getByText('Estudio #20')).toBeInTheDocument()
    expect(first.getByText('Volumen: 3.5 ml')).toBeInTheDocument()

    expect(second.getByText('Muestra #11')).toBeInTheDocument()
    expect(second.getByText('Estudio #21')).toBeInTheDocument()
    expect(second.getByText('Volumen: 4 ml')).toBeInTheDocument()
  })

  it('enables only the first pending stop', async () => {
    mockApi({
      [ROUTE_ENDPOINT]: {
        body: createRoute(),
      },
    })

    renderPage()
    await waitForRoute()

    expect(getFirstPickupButton()).toBeEnabled()
    expect(getSecondPickupButton()).toBeDisabled()
  })

  it('does not allow skipping previous stops', async () => {
    const mock = mockApi({
      [ROUTE_ENDPOINT]: {
        body: createRoute(),
      },
    })

    const user = userEvent.setup()

    renderPage()
    await waitForRoute()

    await user.click(getSecondPickupButton())

    expect(
      screen.queryByRole('dialog'),
    ).not.toBeInTheDocument()

    expect(
      queriesTo(
        mock,
        'POST /logistics/daily-route/stops/2/pickup',
      ),
    ).toHaveLength(0)
  })

  it('does not allow confirming a stop without samples', async () => {
    mockApi({
      [ROUTE_ENDPOINT]: {
        body: createRoute({
          stops: [
            {
              ...FIRST_STOP,
              samples: [],
            },
            SECOND_STOP,
          ],
        }),
      },
    })

    renderPage()
    await waitForRoute()

    expect(getFirstPickupButton()).toBeDisabled()
    expect(getSecondPickupButton()).toBeDisabled()

    expect(
      screen.getByText('No hay muestras asignadas.'),
    ).toBeInTheDocument()
  })

  it('does not allow confirming an already completed stop', async () => {
    mockApi({
      [ROUTE_ENDPOINT]: {
        body: createRoute({
          stops: [
            COMPLETED_FIRST_STOP,
            SECOND_STOP,
          ],
        }),
      },
    })

    renderPage()
    await waitForRoute()

    expect(
      within(
        getStopCard('1. Laboratorio Norte'),
      ).queryByRole('button', {
        name: 'Confirmar retiro',
      }),
    ).not.toBeInTheDocument()

    expect(getSecondPickupButton()).toBeEnabled()
  })

  it('does not allow pickups on a delivered route', async () => {
    mockApi({
      [ROUTE_ENDPOINT]: {
        body: createRoute({
          arrived_at: PICKUP_TIME,
          stops: [
            COMPLETED_FIRST_STOP,
            COMPLETED_SECOND_STOP,
          ],
        }),
      },
    })

    renderPage()
    await waitForRoute()

    expect(
      screen.getByText(
        /El recorrido ya fue entregado en el laboratorio central/,
      ),
    ).toBeInTheDocument()

    expect(
      screen.queryByRole('button', {
        name: 'Confirmar retiro',
      }),
    ).not.toBeInTheDocument()
  })

  it('does not allow pickups on a historical route', async () => {
    mockApi({
      [ROUTE_ENDPOINT]: {
        body: createRoute({
          date: PREVIOUS_DATE,
        }),
      },
    })

    renderPage()
    await waitForRoute()

    expect(getFirstPickupButton()).toBeDisabled()
    expect(getSecondPickupButton()).toBeDisabled()

    expect(
      screen.getByText(
        /El recorrido corresponde a una fecha anterior/,
      ),
    ).toBeInTheDocument()
  })

  it('displays an empty daily route', async () => {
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
        'No hay muestras pendientes de retiro para hoy.',
      ),
    ).toBeInTheDocument()

    expect(
      screen.queryByRole('button', {
        name: 'Confirmar retiro',
      }),
    ).not.toBeInTheDocument()
  })

  it('displays the absence of a daily route', async () => {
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
        'No tenés un recorrido asignado para hoy.',
      ),
    ).toBeInTheDocument()
  })

  it('opens the pickup confirmation dialog', async () => {
    mockApi({
      [ROUTE_ENDPOINT]: {
        body: createRoute(),
      },
    })

    const user = userEvent.setup()

    renderPage()

    const dialog = await openConfirmation(user)

    expect(dialog).toBeInTheDocument()

    expect(
      within(dialog).getByText('Laboratorio Norte'),
    ).toBeInTheDocument()

    expect(
      within(dialog).getByText(
        'Calle 10 N.º 100, Buenos Aires',
      ),
    ).toBeInTheDocument()
  })

  it('displays the assigned samples inside the confirmation dialog', async () => {
    mockApi({
      [ROUTE_ENDPOINT]: {
        body: createRoute(),
      },
    })

    const user = userEvent.setup()

    renderPage()

    const dialog = await openConfirmation(user)
    const content = within(dialog)

    expect(
      content.getByText('Muestras a retirar (1)'),
    ).toBeInTheDocument()

    expect(content.getByText('Muestra #10')).toBeInTheDocument()
    expect(content.getByText('Estudio #20')).toBeInTheDocument()
    expect(content.getByText('Volumen: 3.5 ml')).toBeInTheDocument()

    expect(
      content.queryByText('Muestra #11'),
    ).not.toBeInTheDocument()
  })

  it('allows cancelling without registering a pickup', async () => {
    const mock = mockApi({
      [ROUTE_ENDPOINT]: {
        body: createRoute(),
      },
    })

    const user = userEvent.setup()

    renderPage()

    const dialog = await openConfirmation(user)

    await user.click(
      within(dialog).getByRole('button', {
        name: 'Cancelar',
      }),
    )

    await waitForConfirmationToClose()

    expect(
      queriesTo(mock, PICKUP_ENDPOINT),
    ).toHaveLength(0)

    expect(getFirstPickupButton()).toBeEnabled()
  })

  it('registers the pickup using the correct endpoint and date without a body', async () => {
    const mock = mockSuccessfulPickup()
    const user = userEvent.setup()

    renderPage()
    await confirmPickup(user)
    await waitForConfirmationToClose()

    expect(
      queriesTo(mock, PICKUP_ENDPOINT).map(
        (query) => query.get('date'),
      ),
    ).toEqual([getOperationalDate()])

    const pickupRequests = mock.mock.calls.filter(
      ([input, init]) => {
        const url = new URL(String(input), 'http://localhost')

        return (
          init?.method === 'POST' &&
          url.pathname === '/logistics/daily-route/stops/1/pickup'
        )
      },
    )

    expect(pickupRequests).toHaveLength(1)
    expect(pickupRequests[0][1]?.body).toBeUndefined()

    expect(
      queriesTo(mock, ROUTE_ENDPOINT),
    ).toHaveLength(2)
  })

  it('prevents duplicate submissions while registering a pickup', async () => {
    let resolvePickup:
      | ((response: Response) => void)
      | undefined

    let pickupRequests = 0
    let currentRoute = createRoute()

    vi.stubGlobal(
      'fetch',
      vi.fn(
        (input: RequestInfo | URL, init?: RequestInit) => {
          const url = new URL(String(input), 'http://localhost')

          if (
            init?.method === 'POST' &&
            url.pathname.endsWith('/pickup')
          ) {
            pickupRequests += 1

            return new Promise<Response>((resolve) => {
              resolvePickup = resolve
            })
          }

          return Promise.resolve(
            jsonResponse(currentRoute),
          )
        },
      ),
    )

    const user = userEvent.setup()

    renderPage()

    const dialog = await openConfirmation(user)

    await user.click(
      within(dialog).getByRole('button', {
        name: 'Confirmar retiro',
      }),
    )

    const submittingButton = within(dialog).getByRole(
      'button',
      {
        name: 'Registrando...',
      },
    )

    expect(submittingButton).toBeDisabled()

    expect(
      within(dialog).getByRole('button', {
        name: 'Cancelar',
      }),
    ).toBeDisabled()

    await user.click(submittingButton)

    expect(pickupRequests).toBe(1)

    currentRoute = createRoute({
      stops: [
        COMPLETED_FIRST_STOP,
        SECOND_STOP,
      ],
    })

    await act(async () => {
      resolvePickup!(
        jsonResponse(PICKUP_CONFIRMATION),
      )
    })

    await waitForConfirmationToClose()

    expect(pickupRequests).toBe(1)
  })

  it('marks the stop as completed after a successful pickup', async () => {
    mockSuccessfulPickup()

    const user = userEvent.setup()

    renderPage()
    await confirmPickup(user)
    await waitForConfirmationToClose()

    expect(
      within(
        getStopCard('1. Laboratorio Norte'),
      ).getByText('Completado'),
    ).toBeInTheDocument()

    expect(
      screen.getByText(
        'Se registró correctamente el retiro de muestras de Laboratorio Norte.',
      ),
    ).toBeInTheDocument()
  })

  it('enables the next stop after confirming the previous pickup', async () => {
    mockSuccessfulPickup()

    const user = userEvent.setup()

    renderPage()
    await waitForRoute()

    expect(getSecondPickupButton()).toBeDisabled()

    await confirmPickup(user)
    await waitForConfirmationToClose()

    expect(getSecondPickupButton()).toBeEnabled()
  })

  it('indicates when every pickup has been completed', async () => {
    mockApi({
      [ROUTE_ENDPOINT]: {
        body: createRoute({
          stops: [
            COMPLETED_FIRST_STOP,
            COMPLETED_SECOND_STOP,
          ],
        }),
      },
    })

    renderPage()

    expect(
      await screen.findByText(
        'Se completaron todos los retiros del recorrido.',
      ),
    ).toBeInTheDocument()

    expect(
      screen.queryByRole('button', {
        name: 'Confirmar retiro',
      }),
    ).not.toBeInTheDocument()
  })

  it('displays a business error returned by the pickup endpoint', async () => {
    mockApi({
      [ROUTE_ENDPOINT]: {
        body: createRoute(),
      },

      [PICKUP_ENDPOINT]: {
        status: 409,
        body: {
          detalle: 'La muestra ya no está disponible para retiro.',
          code: 'study_not_ready_for_pickup',
        },
      },
    })

    const user = userEvent.setup()

    renderPage()
    await confirmPickup(user)
    await waitForConfirmationToClose()

    expect(
      screen.getByRole('alert'),
    ).toHaveTextContent(
      'La muestra ya no está disponible para retiro.',
    )

    expect(
      screen.queryByText(
        /Se registró correctamente el retiro/,
      ),
    ).not.toBeInTheDocument()
  })

  it('recovers the persisted route after a failed pickup request', async () => {
    let routeRequests = 0

    const mock = mockApi({
      [ROUTE_ENDPOINT]: () => {
        routeRequests += 1

        return {
          body:
            routeRequests === 1
              ? createRoute()
              : createRoute({
                  stops: [
                    COMPLETED_FIRST_STOP,
                    SECOND_STOP,
                  ],
                }),
        }
      },

      [PICKUP_ENDPOINT]: {
        status: 409,
        body: {
          detalle: 'El retiro ya fue confirmado.',
          code: 'pickup_already_confirmed',
        },
      },
    })

    const user = userEvent.setup()

    renderPage()
    await confirmPickup(user)
    await waitForConfirmationToClose()

    expect(
      within(
        getStopCard('1. Laboratorio Norte'),
      ).getByText('Completado'),
    ).toBeInTheDocument()

    expect(getSecondPickupButton()).toBeEnabled()

    expect(
      queriesTo(mock, ROUTE_ENDPOINT),
    ).toHaveLength(2)
  })

  it('preserves a successful pickup when the subsequent route request fails', async () => {
    let routeRequests = 0

    mockApi({
      [ROUTE_ENDPOINT]: () => {
        routeRequests += 1

        return routeRequests === 1
          ? {
              body: createRoute(),
            }
          : {
              status: 503,
              body: {
                detalle: 'Service unavailable',
              },
            }
      },

      [PICKUP_ENDPOINT]: {
        body: PICKUP_CONFIRMATION,
      },
    })

    const user = userEvent.setup()

    renderPage()
    await confirmPickup(user)
    await waitForConfirmationToClose()

    expect(
      within(
        getStopCard('1. Laboratorio Norte'),
      ).getByText('Completado'),
    ).toBeInTheDocument()

    expect(
      screen.getByRole('alert'),
    ).toHaveTextContent(
      'El retiro fue registrado, pero no se pudo actualizar el recorrido.',
    )

    expect(getSecondPickupButton()).toBeDisabled()
  })

  it('blocks further pickups when the persisted route cannot be verified', async () => {
    let routeRequests = 0

    mockApi({
      [ROUTE_ENDPOINT]: () => {
        routeRequests += 1

        return routeRequests === 1
          ? {
              body: createRoute(),
            }
          : {
              status: 503,
              body: {
                detalle: 'Service unavailable',
              },
            }
      },

      [PICKUP_ENDPOINT]: {
        status: 500,
        body: {
          detalle: 'Internal persistence error',
        },
      },
    })

    const user = userEvent.setup()

    renderPage()
    await confirmPickup(user)
    await waitForConfirmationToClose()

    expect(getFirstPickupButton()).toBeDisabled()
    expect(getSecondPickupButton()).toBeDisabled()

    expect(
      screen.getByText(
        /Las confirmaciones de retiro están temporalmente deshabilitadas/,
      ),
    ).toBeInTheDocument()

    expect(
      screen.getByRole('alert'),
    ).toHaveTextContent(
      'No se pudo verificar el estado actual del recorrido.',
    )
  })

  it('restores pickup eligibility after manually refreshing the route', async () => {
    let routeRequests = 0

    mockApi({
      [ROUTE_ENDPOINT]: () => {
        routeRequests += 1

        if (routeRequests === 1) {
          return {
            body: createRoute(),
          }
        }

        if (routeRequests === 2) {
          return {
            status: 503,
            body: {
              detalle: 'Service unavailable',
            },
          }
        }

        return {
          body: createRoute({
            stops: [
              COMPLETED_FIRST_STOP,
              SECOND_STOP,
            ],
          }),
        }
      },

      [PICKUP_ENDPOINT]: {
        body: PICKUP_CONFIRMATION,
      },
    })

    const user = userEvent.setup()

    renderPage()
    await confirmPickup(user)
    await waitForConfirmationToClose()

    expect(getSecondPickupButton()).toBeDisabled()

    await user.click(
      screen.getByRole('button', {
        name: 'Actualizar recorrido',
      }),
    )

    await waitFor(() => {
      expect(getSecondPickupButton()).toBeEnabled()
    })

    expect(
      screen.queryByRole('alert'),
    ).not.toBeInTheDocument()

    expect(
      screen.queryByText(
        /Las confirmaciones de retiro están temporalmente deshabilitadas/,
      ),
    ).not.toBeInTheDocument()

    expect(routeRequests).toBe(3)
  })

  it('displays the pickup timestamp returned by the backend', async () => {
    mockSuccessfulPickup()

    const user = userEvent.setup()

    renderPage()
    await confirmPickup(user)
    await waitForConfirmationToClose()

    expect(
      within(
        getStopCard('1. Laboratorio Norte'),
      ).getByText(
        `Retiro registrado: ${formatLogisticsDateTime(PICKUP_TIME)}`,
      ),
    ).toBeInTheDocument()
  })
})