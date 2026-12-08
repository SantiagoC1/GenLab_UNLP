import {
  API_URL,
  SESSION_EXPIRED_EVENT,
  ApiError,
  api,
  errorMessage,
} from './api'
import { clearSession, readSession } from './session'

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

export interface DeliveryStatus {
  route_id: number | null
  date: string
  total_stops: number
  completed_stops: number
  can_deliver: boolean
  delivered_at: string | null
  study_count: number | null
}

export interface DeliveryResponse {
  route_id: number
  date: string
  delivered_at: string
  study_count: number
  batch_ids: number[]
}

export function getDeliveryStatus(
  routeDate: string,
  signal?: AbortSignal,
): Promise<DeliveryStatus> {
  return api<DeliveryStatus>(
    `/logistics/delivery/status?date=${encodeURIComponent(routeDate)}`,
    { signal },
  )
}

export function registerDelivery(
  routeDate: string,
): Promise<DeliveryResponse> {
  return api<DeliveryResponse>(
    `/logistics/delivery?date=${encodeURIComponent(routeDate)}`,
    { method: 'POST' },
  )
}

export function canRegisterDelivery(
  status: DeliveryStatus,
  operationalDate: string = getOperationalDate(),
): boolean {
  return (
    status.route_id !== null &&
    status.date === operationalDate &&
    status.total_stops > 0 &&
    status.completed_stops === status.total_stops &&
    status.delivered_at === null &&
    status.can_deliver
  )
}

export function applyDeliveryConfirmation(
  status: DeliveryStatus,
  confirmation: DeliveryResponse,
): DeliveryStatus {
  return {
    ...status,
    route_id: confirmation.route_id,
    date: confirmation.date,
    delivered_at: confirmation.delivered_at,
    study_count: confirmation.study_count,
    can_deliver: false,
  }
}

export type BatchState =
  | 'Abierto'
  | 'Cerrado'
  | 'Autorizado'
  | 'RetiroProgramado'
  | 'EnViajeACorea'

export type BatchClosureReason =
  | 'capacity'
  | 'pompe_urgent'

export type FedexRequestStatus =
  | 'requesting'
  | 'confirmed'
  | 'rejected'
  | 'uncertain'

export interface Batch {
  id: number
  state: BatchState
  study_count: number
  is_urgent: boolean
  closure_reason: BatchClosureReason | null
  created_at: string
  closed_at: string | null
  authorized_at: string | null
  authorization_started_at?: string | null
  has_csv: boolean
  has_permit: boolean
  authorization_error: string | null
  can_authorize?: boolean
  can_schedule_pickup: boolean
  scheduled_pickup_at: string | null
  collected_at: string | null
  fedex_url: string | null
  fedex_request_status?: FedexRequestStatus | null
  fedex_request_error?: string | null
}

export interface BatchStudy {
  id: number
  batch_id: number
  state: string
  pompe_urgent: boolean
}

export function getBatches(
  signal?: AbortSignal,
): Promise<Batch[]> {
  return api<Batch[]>('/logistics/batches', {
    signal,
  })
}

export function getBatchStudies(
  batchId: number,
  signal?: AbortSignal,
): Promise<BatchStudy[]> {
  return api<BatchStudy[]>(
    `/logistics/batches/${batchId}/studies`,
    { signal },
  )
}

export function formatBatchState(
  state: BatchState,
): string {
  const labels: Record<BatchState, string> = {
    Abierto: 'Abierto',
    Cerrado: 'Cerrado',
    Autorizado: 'Autorizado',
    RetiroProgramado: 'Retiro programado',
    EnViajeACorea: 'En viaje a Corea',
  }

  return labels[state] ?? state
}

export function formatBatchClosureReason(
  reason: BatchClosureReason | null,
): string {
  switch (reason) {
    case 'capacity':
      return 'Capacidad máxima alcanzada'

    case 'pompe_urgent':
      return 'Urgencia de Pompe'

    default:
      return 'Sin cierre registrado'
  }
}

export interface FedexShipment {
  batch_id: number
  scheduled_pickup_at: string
  collected_at: string | null
  status: 'Programado' | 'Retirado'
  tracking_url: string
}

export function getFedexHolidays(
  signal?: AbortSignal,
): Promise<string[]> {
  return api<string[]>('/logistics/fedex/holidays', {
    signal,
  })
}

export function scheduleFedexPickup(
  batchId: number,
  scheduledAt: string,
): Promise<FedexShipment> {
  return api<FedexShipment>(
    `/logistics/batches/${batchId}/schedule-pickup`,
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        scheduled_at: scheduledAt,
      }),
    },
  )
}

export function refreshFedexPickup(
  batchId: number,
): Promise<FedexShipment> {
  return api<FedexShipment>(
    `/logistics/batches/${batchId}/refresh-pickup`,
    {
      method: 'POST',
    },
  )
}

export function isFedexRequestPending(
  batch: Batch,
): boolean {
  return (
    batch.fedex_request_status === 'requesting' ||
    batch.fedex_request_status === 'uncertain'
  )
}

export function canScheduleFedexPickup(
  batch: Batch,
): boolean {
  return (
    batch.state === 'Autorizado' &&
    batch.has_permit &&
    batch.study_count > 0 &&
    batch.can_schedule_pickup &&
    !batch.fedex_url &&
    !isFedexRequestPending(batch) &&
    batch.fedex_request_status !== 'confirmed'
  )
}

export function buildFedexScheduledAt(
  value: string,
): string {
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(value)) {
    throw new Error('Invalid pickup date or time')
  }

  const scheduledAt = `${value}:00-03:00`
  const parsedDate = new Date(scheduledAt)

  if (Number.isNaN(parsedDate.getTime())) {
    throw new Error('Invalid pickup date or time')
  }

  return scheduledAt
}

export function applyFedexShipment(
  batch: Batch,
  shipment: FedexShipment,
): Batch {
  if (batch.id !== shipment.batch_id) {
    return batch
  }

  return {
    ...batch,
    state:
      shipment.status === 'Retirado'
        ? 'EnViajeACorea'
        : 'RetiroProgramado',
    scheduled_pickup_at: shipment.scheduled_pickup_at,
    collected_at: shipment.collected_at,
    fedex_url: shipment.tracking_url,
    fedex_request_status: 'confirmed',
    fedex_request_error: null,
    can_schedule_pickup: false,
  }
}

export function fedexErrorMessage(
  error: unknown,
): string {
  if (error instanceof ApiError) {
    switch (error.code) {
      case 'fedex_request_rejected':
        return (
          'FedEx rechazó la solicitud de retiro. ' +
          'Actualizá el lote antes de programar un nuevo retiro.'
        )

      case 'fedex_request_uncertain':
        return (
          'No se pudo confirmar si FedEx creó el retiro. ' +
          'No vuelvas a programarlo hasta verificar la solicitud.'
        )

      case 'fedex_request_already_active':
        return (
          'Existe una solicitud de retiro pendiente de confirmación. ' +
          'Actualizá el lote para consultar su estado.'
        )

      case 'fedex_tracking_unavailable':
        return (
          'No se pudo consultar el estado del retiro en FedEx. ' +
          'Volvé a consultar el seguimiento más tarde.'
        )

      case 'fedex_persistence_error':
        return (
          'No se pudo verificar el registro de la operación. ' +
          'Actualizá el lote antes de realizar otra solicitud.'
        )

      case 'invalid_pickup_date':
      case 'invalid_pickup_business_day':
      case 'invalid_pickup_time':
      case 'fedex_pickup_not_due':
        return errorMessage(error)
    }

    if (error.status === 422) {
      return (
        'Verificá que la fecha sea futura, hábil ' +
        'y entre las 9:00 y las 18:00.'
      )
    }

    if (error.status === 409) {
      return errorMessage(error)
    }

    if (error.status === 502) {
      return (
        'No se pudo completar la comunicación con FedEx. ' +
        'Actualizá el lote para verificar su estado.'
      )
    }

    if (error.status >= 500) {
      return (
        'No se pudo verificar la operación. ' +
        'Actualizá el lote antes de volver a intentarlo.'
      )
    }

    return errorMessage(error)
  }

  return (
    'No se pudo verificar la operación. ' +
    'Revisá la conexión y actualizá el lote.'
  )
}

export function getFedexTrackingUrl(
  value: string | null,
): string | null {
  if (!value) {
    return null
  }

  try {
    const url = new URL(value)

    if (
      url.protocol !== 'https:' ||
      url.username ||
      url.password
    ) {
      return null
    }

    return url.href
  } catch {
    return null
  }
}

export interface BatchAuthorization {
  batch_id: number
  state: 'Autorizado' | 'RetiroProgramado' | 'EnViajeACorea'
  authorized_at: string
  has_csv: boolean
  has_permit: boolean
}

export type BatchDocumentType = 'csv' | 'permit'

export function authorizeBatch(
  batchId: number,
): Promise<BatchAuthorization> {
  return api<BatchAuthorization>(
    `/logistics/batches/${batchId}/authorize`,
    {
      method: 'POST',
    },
  )
}

export function isBatchAuthorizationPending(
  batch: Batch,
): boolean {
  return (
    batch.state === 'Cerrado' &&
    Boolean(batch.authorization_started_at)
  )
}

export function canAuthorizeBatch(
  batch: Batch,
): boolean {
  return (
    batch.state === 'Cerrado' &&
    batch.study_count > 0 &&
    batch.can_authorize === true &&
    !batch.authorized_at &&
    !batch.has_permit &&
    !isBatchAuthorizationPending(batch)
  )
}

export function applyBatchAuthorization(
  batch: Batch,
  authorization: BatchAuthorization,
): Batch {
  if (batch.id !== authorization.batch_id) {
    return batch
  }

  return {
    ...batch,
    state: authorization.state,
    authorized_at: authorization.authorized_at,
    authorization_started_at: null,
    authorization_error: null,
    has_csv: authorization.has_csv,
    has_permit: authorization.has_permit,
    can_authorize: false,
    can_schedule_pickup:
      authorization.state === 'Autorizado' &&
      authorization.has_permit &&
      batch.study_count > 0 &&
      !batch.fedex_url &&
      (
        batch.fedex_request_status == null ||
        batch.fedex_request_status === 'rejected'
      ),
  }
}

export function ministryErrorMessage(
  error: unknown,
): string {
  if (error instanceof ApiError) {
    return errorMessage(error)
  }

  return (
    'No se pudo confirmar la operación. ' +
    'Verificá tu conexión y actualizá los lotes.'
  )
}

export async function downloadBatchDocument(
  batchId: number,
  documentType: BatchDocumentType,
): Promise<void> {
  const session = readSession()

  if (!session) {
    throw new ApiError(
      401,
      'Tu sesión no está disponible. Volvé a ingresar.',
      'invalid_session',
    )
  }

  const response = await fetch(
    `${API_URL}/logistics/batches/${batchId}/documents/${documentType}`,
    {
      method: 'GET',
      cache: 'no-store',
      headers: {
        Authorization: `Bearer ${session.token}`,
      },
    },
  )

  if (!response.ok) {
    const body = await response.json().catch(() => ({}))

    if (
      response.status === 401 &&
      body.code === 'invalid_session' &&
      readSession()?.token === session.token
    ) {
      clearSession()

      window.dispatchEvent(
        new Event(SESSION_EXPIRED_EVENT),
      )
    }

    throw new ApiError(
      response.status,
      body.detalle ??
        body.detail ??
        'No se pudo descargar el documento.',
      body.code,
      body.errors ?? [],
    )
  }

  if (readSession()?.token !== session.token) {
    throw new ApiError(
      401,
      'La sesión cambió durante la descarga.',
    )
  }

  const content = await response.blob()

  if (content.size === 0) {
    throw new Error('Empty batch document')
  }

  if (readSession()?.token !== session.token) {
    throw new ApiError(
      401,
      'La sesión cambió durante la descarga.',
    )
  }

  const filename =
    documentType === 'csv'
      ? `GenLab-lote-${batchId}-pacientes.csv`
      : `GenLab-lote-${batchId}-permiso.pdf`

  const objectUrl = URL.createObjectURL(content)

  const link = document.createElement('a')

  link.href = objectUrl
  link.download = filename

  try {
    document.body.appendChild(link)
    link.click()
  } finally {
    link.remove()

    window.setTimeout(() => {
      URL.revokeObjectURL(objectUrl)
    }, 1000)
  }
}