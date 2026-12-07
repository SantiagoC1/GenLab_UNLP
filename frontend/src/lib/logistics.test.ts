import { ApiError } from './api'
import { mockApi } from '../test-utils'
import {
  applyPickupConfirmation,
  canRegisterPickup,
  formatLogisticsDateTime,
  getDailyRoute,
  getNextPendingStop,
  getOperationalDate,
  logisticsErrorMessage,
  registerPickup,
  sortRouteStops,
  type DailyRoute,
  type PickupResponse,
  type RouteStop,
} from './logistics'

const ROUTE_DATE = '2026-12-03'
const PICKUP_TIME = '2026-12-03T15:00:00Z'

const FIRST_STOP: RouteStop = {
  laboratory_id: 1,
  laboratory: 'Laboratorio A',
  address: 'Test address A',
  province: 'Buenos Aires',
  position: 1,
  latitude: -34.92,
  longitude: -57.95,
  picked_up_at: null,
  samples: [
    {
      sample_id: 10,
      study_id: 20,
      volume_ml: 3.5,
      taken_at: '2026-12-03T14:00:00Z',
    },
  ],
}

const SECOND_STOP: RouteStop = {
  ...FIRST_STOP,
  laboratory_id: 2,
  laboratory: 'Laboratorio B',
  address: 'Test address B',
  position: 2,
  samples: [
    {
      sample_id: 11,
      study_id: 21,
      volume_ml: 4,
      taken_at: '2026-12-03T14:10:00Z',
    },
  ],
}

function createRoute(
  overrides: Partial<DailyRoute> = {},
): DailyRoute {
  return {
    id: 1,
    date: ROUTE_DATE,
    province: 'Buenos Aires',
    arrived_at: null,
    stops: [
      {
        ...FIRST_STOP,
        samples: [...FIRST_STOP.samples],
      },
      {
        ...SECOND_STOP,
        samples: [...SECOND_STOP.samples],
      },
    ],
    ...overrides,
  }
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('Logistics operational date', () => {
  it('uses the Argentine date before midnight', () => {
    expect(
      getOperationalDate(
        new Date('2026-12-04T02:59:59Z'),
      ),
    ).toBe('2026-12-03')
  })

  it('changes the operational date at midnight in Argentina', () => {
    expect(
      getOperationalDate(
        new Date('2026-12-04T03:00:00Z'),
      ),
    ).toBe('2026-12-04')
  })

  it('formats timestamps using Argentine local time', () => {
    expect(
      formatLogisticsDateTime(PICKUP_TIME),
    ).toContain('12:00:00')
  })
})

describe('Logistics API', () => {
  it('requests the daily route for the selected date', async () => {
    const route = createRoute()

    const mock = mockApi({
      'GET /logistics/daily-route': {
        body: route,
      },
    })

    await expect(getDailyRoute(ROUTE_DATE)).resolves.toEqual(route)

    expect(mock).toHaveBeenCalledOnce()

    expect(mock.mock.calls[0][0]).toEqual(
      expect.stringContaining(
        `/logistics/daily-route?date=${ROUTE_DATE}`,
      ),
    )
  })

  it('registers a pickup without sending a request body', async () => {
    const confirmation: PickupResponse = {
      laboratory_id: 1,
      picked_up_at: PICKUP_TIME,
      status: 'Completed',
    }

    const mock = mockApi({
      'POST /logistics/daily-route/stops/1/pickup': {
        body: confirmation,
      },
    })

    await expect(
      registerPickup(1, ROUTE_DATE),
    ).resolves.toEqual(confirmation)

    expect(mock).toHaveBeenCalledOnce()

    expect(mock.mock.calls[0][0]).toEqual(
      expect.stringContaining(
        `/logistics/daily-route/stops/1/pickup?date=${ROUTE_DATE}`,
      ),
    )

    expect(mock.mock.calls[0][1]?.method).toBe('POST')
    expect(mock.mock.calls[0][1]?.body).toBeUndefined()
  })
})

describe('Logistics route order', () => {
  it('sorts stops without mutating the original array', () => {
    const stops = [SECOND_STOP, FIRST_STOP]

    expect(
      sortRouteStops(stops).map((stop) => stop.position),
    ).toEqual([1, 2])

    expect(
      stops.map((stop) => stop.position),
    ).toEqual([2, 1])
  })

  it('identifies the first pending stop', () => {
    expect(
      getNextPendingStop(createRoute())?.laboratory_id,
    ).toBe(1)
  })

  it('identifies the next stop after a completed pickup', () => {
    const route = createRoute({
      stops: [
        {
          ...FIRST_STOP,
          picked_up_at: PICKUP_TIME,
        },
        SECOND_STOP,
      ],
    })

    expect(
      getNextPendingStop(route)?.laboratory_id,
    ).toBe(2)
  })

  it('returns no pending stop for an empty route', () => {
    expect(
      getNextPendingStop(createRoute({ stops: [] })),
    ).toBeUndefined()
  })

  it('returns no pending stop for a delivered route', () => {
    expect(
      getNextPendingStop(
        createRoute({ arrived_at: PICKUP_TIME }),
      ),
    ).toBeUndefined()
  })

  it('returns no pending stop when the route does not exist', () => {
    expect(
      getNextPendingStop(createRoute({ id: null })),
    ).toBeUndefined()
  })

  it('returns no pending stop when all pickups are completed', () => {
    const route = createRoute({
      stops: [
        { ...FIRST_STOP, picked_up_at: PICKUP_TIME },
        { ...SECOND_STOP, picked_up_at: PICKUP_TIME },
      ],
    })

    expect(getNextPendingStop(route)).toBeUndefined()
  })
})

describe('Pickup eligibility', () => {
  it('allows the first pending stop on the operational date', () => {
    expect(
      canRegisterPickup(createRoute(), 1, ROUTE_DATE),
    ).toBe(true)
  })

  it('does not allow skipping previous stops', () => {
    expect(
      canRegisterPickup(createRoute(), 2, ROUTE_DATE),
    ).toBe(false)
  })

  it('does not allow confirming an unknown laboratory', () => {
    expect(
      canRegisterPickup(createRoute(), 999, ROUTE_DATE),
    ).toBe(false)
  })

  it('does not allow confirming a historical route', () => {
    expect(
      canRegisterPickup(createRoute(), 1, '2026-12-04'),
    ).toBe(false)
  })

  it('does not allow confirming a future route', () => {
    expect(
      canRegisterPickup(createRoute(), 1, '2026-12-02'),
    ).toBe(false)
  })

  it('does not allow confirming a delivered route', () => {
    expect(
      canRegisterPickup(
        createRoute({ arrived_at: PICKUP_TIME }),
        1,
        ROUTE_DATE,
      ),
    ).toBe(false)
  })

  it('does not allow confirming a stop without samples', () => {
    const route = createRoute({
      stops: [
        { ...FIRST_STOP, samples: [] },
        SECOND_STOP,
      ],
    })

    expect(
      canRegisterPickup(route, 1, ROUTE_DATE),
    ).toBe(false)

    expect(
      canRegisterPickup(route, 2, ROUTE_DATE),
    ).toBe(false)
  })

  it('does not allow confirming an already completed stop', () => {
    const route = createRoute({
      stops: [
        { ...FIRST_STOP, picked_up_at: PICKUP_TIME },
        SECOND_STOP,
      ],
    })

    expect(
      canRegisterPickup(route, 1, ROUTE_DATE),
    ).toBe(false)

    expect(
      canRegisterPickup(route, 2, ROUTE_DATE),
    ).toBe(true)
  })

  it('does not allow confirming a nonexistent route', () => {
    expect(
      canRegisterPickup(
        createRoute({ id: null }),
        1,
        ROUTE_DATE,
      ),
    ).toBe(false)
  })
})

describe('Pickup confirmation', () => {
  it('updates only the confirmed stop without mutating the route', () => {
    const route = createRoute()

    const updatedRoute = applyPickupConfirmation(route, {
      laboratory_id: 1,
      picked_up_at: PICKUP_TIME,
      status: 'Completed',
    })

    expect(updatedRoute.stops[0].picked_up_at).toBe(PICKUP_TIME)
    expect(updatedRoute.stops[1]).toEqual(route.stops[1])

    expect(updatedRoute.stops[0].samples).toEqual(
      route.stops[0].samples,
    )

    expect(route.stops[0].picked_up_at).toBeNull()
    expect(updatedRoute.arrived_at).toBeNull()
    expect(updatedRoute.id).toBe(route.id)
  })
})

describe('Logistics error messages', () => {
  it.each([403, 404, 409])(
    'preserves the business error returned with HTTP %s',
    (status) => {
      const message = 'No se puede confirmar el retiro.'

      expect(
        logisticsErrorMessage(
          new ApiError(status, message),
        ),
      ).toBe(message)
    },
  )

  it('does not expose internal server error details', () => {
    expect(
      logisticsErrorMessage(
        new ApiError(500, 'Internal database error'),
      ),
    ).not.toContain('Internal database error')
  })

  it('shows a safe message for connection errors', () => {
    expect(
      logisticsErrorMessage(
        new TypeError('Failed to fetch'),
      ),
    ).toContain('Verificá tu conexión')
  })
})