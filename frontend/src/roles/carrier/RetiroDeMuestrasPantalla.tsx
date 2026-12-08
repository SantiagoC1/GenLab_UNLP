import { useEffect, useRef, useState } from 'react'
import { Alert } from '../../components/Alert'
import { Button } from '../../components/Button'
import { Modal } from '../../components/Modal'
import { LoadingRows } from '../../components/Skeleton'
import { PageHeader } from '../../components/PageHeader'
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
  type RouteStop,
} from '../../lib/logistics'

function formatDate(value: string): string {
  const [year, month, day] = value.split('-')

  return `${day}/${month}/${year}`
}

export default function RetiroDeMuestrasPantalla() {
  const [selectedDate, setSelectedDate] = useState(getOperationalDate)
  const [dailyRoute, setDailyRoute] = useState<DailyRoute | null>(null)
  const [isLoading, setIsLoading] = useState(true)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [requiresRefresh, setRequiresRefresh] = useState(false)
  const [refreshVersion, setRefreshVersion] = useState(0)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [selectedStop, setSelectedStop] = useState<RouteStop | null>(null)

  const submissionLock = useRef(false)

  useEffect(() => {
    const controller = new AbortController()
    let isActive = true

    setIsLoading(true)
    setError('')

    getDailyRoute(selectedDate, controller.signal)
      .then((route) => {
        if (isActive) {
          setDailyRoute(route)
          setRequiresRefresh(false)
        }
      })
      .catch((requestError: unknown) => {
        if (isActive) {
          setRequiresRefresh(true)
          setError(logisticsErrorMessage(requestError))
        }
      })
      .finally(() => {
        if (isActive) {
          setIsLoading(false)
        }
      })

    return () => {
      isActive = false
      controller.abort()
    }
  }, [selectedDate, refreshVersion])

  const stops = sortRouteStops(dailyRoute?.stops ?? [])

  const nextPendingStop = dailyRoute
    ? getNextPendingStop(dailyRoute)
    : undefined

  const isDelivered = Boolean(dailyRoute?.arrived_at)

  const allPickupsCompleted =
    stops.length > 0 &&
    stops.every((stop) => stop.picked_up_at !== null)

  function isPickupAllowed(laboratoryId: number): boolean {
    return (
      dailyRoute !== null &&
      !isLoading &&
      !isSubmitting &&
      !requiresRefresh &&
      canRegisterPickup(dailyRoute, laboratoryId)
    )
  }

  function getDisabledReason(stop: RouteStop): string | undefined {
    if (requiresRefresh) {
      return 'Actualizá el recorrido antes de continuar.'
    }

    if (isLoading || isSubmitting) {
      return 'Hay una operación en curso.'
    }

    if (dailyRoute?.date !== getOperationalDate()) {
      return 'Solo se pueden registrar retiros del día actual.'
    }

    if (nextPendingStop?.laboratory_id !== stop.laboratory_id) {
      return 'Primero debés completar las paradas anteriores.'
    }

    if (stop.samples.length === 0) {
      return 'El laboratorio no tiene muestras asignadas.'
    }

    return undefined
  }

  function refreshRoute() {
    if (
      isLoading ||
      isSubmitting ||
      submissionLock.current ||
      selectedStop !== null
    ) {
      return
    }

    const operationalDate = getOperationalDate()

    setError('')
    setSuccess('')
    setIsLoading(true)

    if (operationalDate !== selectedDate) {
      setDailyRoute(null)
      setSelectedDate(operationalDate)
    } else {
      setRefreshVersion((version) => version + 1)
    }
  }

  function openConfirmation(stop: RouteStop) {
    if (
      submissionLock.current ||
      !isPickupAllowed(stop.laboratory_id)
    ) {
      return
    }

    setError('')
    setSuccess('')
    setSelectedStop(stop)
  }

  function closeConfirmation() {
    if (!isSubmitting && !submissionLock.current) {
      setSelectedStop(null)
    }
  }

  async function handlePickup() {
    if (
      !selectedStop ||
      !dailyRoute ||
      submissionLock.current ||
      !isPickupAllowed(selectedStop.laboratory_id)
    ) {
      return
    }

    const stop = selectedStop
    const routeDate = dailyRoute.date
    const routeId = dailyRoute.id

    submissionLock.current = true

    setIsSubmitting(true)
    setError('')
    setSuccess('')

    let pickupConfirmed = false
    let pickupError = ''

    try {
      const confirmation = await registerPickup(
        stop.laboratory_id,
        routeDate,
      )

      setDailyRoute((currentRoute) => {
        if (
          currentRoute === null ||
          currentRoute.date !== routeDate
        ) {
          return currentRoute
        }

        return applyPickupConfirmation(
          currentRoute,
          confirmation,
        )
      })

      pickupConfirmed = true

      setSuccess(
        `Se registró correctamente el retiro de muestras de ${stop.laboratory}.`,
      )
    } catch (requestError: unknown) {
      pickupError = logisticsErrorMessage(requestError)
      setError(pickupError)
    }

    try {
      const updatedRoute = await getDailyRoute(routeDate)

      setDailyRoute(updatedRoute)
      setRequiresRefresh(false)

      const updatedStop = updatedRoute.stops.find(
        (item) => item.laboratory_id === stop.laboratory_id,
      )

      if (
        !pickupConfirmed &&
        updatedRoute.id === routeId &&
        updatedRoute.date === routeDate &&
        updatedStop !== undefined &&
        updatedStop.picked_up_at !== null
      ) {
        setError('')
        setSuccess(
          `El retiro de muestras de ${stop.laboratory} figura registrado correctamente en el sistema.`,
        )
      }
    } catch {
      setRequiresRefresh(true)

      if (pickupConfirmed) {
        setError(
          'El retiro fue registrado, pero no se pudo actualizar el recorrido. Actualizá el recorrido antes de continuar.',
        )
      } else {
        setError(
          `${pickupError} No se pudo verificar el estado actual del recorrido. Actualizalo antes de volver a intentar.`,
        )
      }
    } finally {
      setSelectedStop(null)
      setIsSubmitting(false)
      submissionLock.current = false
    }
  }

  return (
    <section className="space-y-5">
      <PageHeader
        title="Retiro de muestras"
        description="Registrá el retiro de las muestras de cada laboratorio."
      />

      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-muted">
          Los laboratorios deben completarse en el orden establecido
          por el recorrido.
        </p>

        <Button
          variant="secondary"
          disabled={
            isLoading ||
            isSubmitting ||
            selectedStop !== null
          }
          onClick={refreshRoute}
        >
          Actualizar recorrido
        </Button>
      </div>

      {isLoading ? (
        <LoadingRows rows={3} label="Cargando recorrido..." />
      ) : !dailyRoute ? (
        !error && (
          <p>No tenés un recorrido asignado para hoy.</p>
        )
      ) : !dailyRoute.id ? (
        <p>No tenés un recorrido asignado para hoy.</p>
      ) : (
        <>
          <p className="text-sm">
            Fecha: {formatDate(dailyRoute.date)}
            {' · '}
            Provincia: {dailyRoute.province}
          </p>

          {dailyRoute.date !== getOperationalDate() && (
            <Alert kind="info">
              El recorrido corresponde a una fecha anterior.
              Actualizalo para consultar el recorrido del día actual.
            </Alert>
          )}

          {isDelivered ? (
            <Alert kind="success">
              El recorrido ya fue entregado en el laboratorio central.
              {' '}
              Fecha y hora de entrega:{' '}
              {formatLogisticsDateTime(dailyRoute.arrived_at!)}.
            </Alert>
          ) : stops.length === 0 ? (
            <Alert kind="info">
              No hay muestras pendientes de retiro para hoy.
            </Alert>
          ) : allPickupsCompleted ? (
            <p className="rounded-lg bg-ok-soft p-3 text-ok">
              Se completaron todos los retiros del recorrido.
            </p>
          ) : null}

          {requiresRefresh && (
            <Alert kind="info">
              Las confirmaciones de retiro están temporalmente
              deshabilitadas hasta recuperar el estado actual
              del recorrido.
            </Alert>
          )}

          <ol className="space-y-3">
            {stops.map((stop) => {
              const isCompleted = stop.picked_up_at !== null
              const pickupAllowed = isPickupAllowed(stop.laboratory_id)

              return (
                <li
                  key={stop.laboratory_id}
                  className="rounded-lg border bg-panel p-4"
                >
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <h2 className="font-semibold">
                        {stop.position}. {stop.laboratory}
                      </h2>

                      <p className="mt-1 text-sm text-muted">
                        {stop.address}, {stop.province}
                      </p>

                      <p
                        className={`mt-2 text-sm font-medium ${
                          isCompleted ? 'text-ok' : 'text-warn'
                        }`}
                      >
                        {isCompleted
                          ? 'Completado'
                          : 'Sin recolectar'}
                      </p>

                      {stop.picked_up_at !== null && (
                        <p className="mt-1 text-sm text-muted">
                          Retiro registrado:{' '}
                          {formatLogisticsDateTime(stop.picked_up_at)}
                        </p>
                      )}
                    </div>

                    {!isCompleted && !isDelivered && (
                      <Button
                        disabled={!pickupAllowed}
                        disabledReason={
                          pickupAllowed
                            ? undefined
                            : getDisabledReason(stop)
                        }
                        onClick={() => openConfirmation(stop)}
                      >
                        Confirmar retiro
                      </Button>
                    )}
                  </div>

                  <div className="mt-4 border-t pt-3">
                    <h3 className="text-sm font-semibold">
                      Muestras asignadas ({stop.samples.length})
                    </h3>

                    {stop.samples.length === 0 ? (
                      <p className="mt-2 text-sm text-muted">
                        No hay muestras asignadas.
                      </p>
                    ) : (
                      <ul className="mt-2 space-y-2">
                        {stop.samples.map((sample) => (
                          <li
                            key={sample.sample_id}
                            className="rounded-control border p-3 text-sm"
                          >
                            <p className="font-medium">
                              Muestra #{sample.sample_id}
                            </p>

                            <p>
                              Estudio #{sample.study_id}
                            </p>

                            <p>
                              Volumen: {sample.volume_ml} ml
                            </p>

                            <p className="text-muted">
                              Extracción:{' '}
                              {formatLogisticsDateTime(sample.taken_at)}
                            </p>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                </li>
              )
            })}
          </ol>
        </>
      )}

      {error && <Alert kind="error">{error}</Alert>}

      {success && <Alert kind="success">{success}</Alert>}

      <Modal
        open={Boolean(selectedStop)}
        title="Confirmar retiro de muestras"
        dismissible={!isSubmitting}
        onClose={closeConfirmation}
        actions={
          <>
            <Button
              variant="secondary"
              disabled={isSubmitting}
              onClick={closeConfirmation}
            >
              Cancelar
            </Button>

            <Button
              disabled={
                isSubmitting ||
                selectedStop === null ||
                !isPickupAllowed(selectedStop.laboratory_id)
              }
              onClick={handlePickup}
            >
              {isSubmitting
                ? 'Registrando...'
                : 'Confirmar retiro'}
            </Button>
          </>
        }
      >
        {selectedStop && (
          <div className="space-y-3">
            <p className="text-sm text-muted">
              ¿Confirmás que retiraste todas las muestras asignadas
              al siguiente laboratorio?
            </p>

            <div className="rounded-lg bg-panel-2 p-4">
              <p className="font-medium text-ink">
                {selectedStop.laboratory}
              </p>

              <p className="text-sm text-muted">
                {selectedStop.address}, {selectedStop.province}
              </p>

              <div className="mt-3 border-t pt-3">
                <p className="text-sm font-semibold">
                  Muestras a retirar ({selectedStop.samples.length})
                </p>

                <ul className="mt-2 space-y-2">
                  {selectedStop.samples.map((sample) => (
                    <li
                      key={sample.sample_id}
                      className="rounded-control border p-2 text-sm"
                    >
                      <p className="font-medium">
                        Muestra #{sample.sample_id}
                      </p>

                      <p>
                        Estudio #{sample.study_id}
                      </p>

                      <p>
                        Volumen: {sample.volume_ml} ml
                      </p>
                    </li>
                  ))}
                </ul>
              </div>
            </div>

            <p className="text-sm text-muted">
              Una vez confirmado, el laboratorio quedará marcado
              como completado.
            </p>
          </div>
        )}
      </Modal>
    </section>
  )
}