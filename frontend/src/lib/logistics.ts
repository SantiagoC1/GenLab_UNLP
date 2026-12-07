import { ApiError, api, errorMessage } from './api'

export const LOGISTICS_TIME_ZONE = 'America/Argentina/Buenos_Aires'

export interface RouteSample {
  sample_id: number
  study_id: number
  volume_ml: number
  taken_at: string
}

export interface RouteStop {
  laboratory_id: number
  laboratory: string
  address: string
  province: string
  position: number
  latitude: number | null
  longitude: number | null
  picked_up_at: string | null
  samples: RouteSample[]
}

export interface DailyRoute {
  id: number | null
  date: string
  province: string | null
  arrived_at: string | null
  stops: RouteStop[]
}

export interface PickupResponse {
  laboratory_id: number
  picked_up_at: string
  status: 'Completed'
}

export function getOperationalDate(
  currentDate: Date = new Date(),
): string {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: LOGISTICS_TIME_ZONE,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).formatToParts(currentDate)

  const year = parts.find((part) => part.type === 'year')?.value
  const month = parts.find((part) => part.type === 'month')?.value
  const day = parts.find((part) => part.type === 'day')?.value

  return `${year}-${month}-${day}`
}

export function formatLogisticsDateTime(value: string): string {
  return new Intl.DateTimeFormat('es-AR', {
    timeZone: LOGISTICS_TIME_ZONE,
    dateStyle: 'short',
    timeStyle: 'medium',
  }).format(new Date(value))
}

export function getDailyRoute(
  routeDate: string,
  signal?: AbortSignal,
): Promise<DailyRoute> {
  return api<DailyRoute>(
    `/logistics/daily-route?date=${encodeURIComponent(routeDate)}`,
    { signal },
  )
}

export function registerPickup(
  laboratoryId: number,
  routeDate: string,
): Promise<PickupResponse> {
  return api<PickupResponse>(
    `/logistics/daily-route/stops/${laboratoryId}/pickup?date=${encodeURIComponent(routeDate)}`,
    { method: 'POST' },
  )
}

export function sortRouteStops(stops: RouteStop[]): RouteStop[] {
  return [...stops].sort(
    (first, second) => first.position - second.position,
  )
}

export function getNextPendingStop(
  route: DailyRoute,
): RouteStop | undefined {
  if (route.id === null || route.arrived_at !== null) {
    return undefined
  }

  return sortRouteStops(route.stops).find(
    (stop) => stop.picked_up_at === null,
  )
}

export function canRegisterPickup(
  route: DailyRoute,
  laboratoryId: number,
  operationalDate: string = getOperationalDate(),
): boolean {
  if (
    route.id === null ||
    route.arrived_at !== null ||
    route.date !== operationalDate
  ) {
    return false
  }

  const nextStop = getNextPendingStop(route)

  return (
    nextStop !== undefined &&
    nextStop.laboratory_id === laboratoryId &&
    nextStop.samples.length > 0
  )
}

export function applyPickupConfirmation(
  route: DailyRoute,
  confirmation: PickupResponse,
): DailyRoute {
  return {
    ...route,
    stops: route.stops.map((stop) =>
      stop.laboratory_id === confirmation.laboratory_id
        ? {
            ...stop,
            picked_up_at: confirmation.picked_up_at,
          }
        : stop,
    ),
  }
}

export function logisticsErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status >= 500) {
      return 'No se pudo completar la operación. Intentá nuevamente en unos minutos.'
    }

    if (
      typeof error.message === 'string' &&
      error.message.trim() !== ''
    ) {
      return errorMessage(error)
    }
  }

  return 'No se pudo completar la operación. Verificá tu conexión y actualizá el recorrido.'
}