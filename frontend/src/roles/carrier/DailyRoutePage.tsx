import { useEffect, useState } from 'react'
import { Alert } from '../../components/Alert'
import { Button } from '../../components/Button'
import { LoadingRows } from '../../components/Skeleton'
import { PageHeader } from '../../components/PageHeader'
import {
  formatLogisticsDateTime,
  getDailyRoute,
  getOperationalDate,
  logisticsErrorMessage,
  sortRouteStops,
  type DailyRoute,
} from '../../lib/logistics'

export default function DailyRoutePage() {
  const [selectedDate, setSelectedDate] = useState(getOperationalDate)
  const [dailyRoute, setDailyRoute] = useState<DailyRoute | null>(null)
  const [error, setError] = useState('')
  const [isLoading, setIsLoading] = useState(true)
  const [refreshVersion, setRefreshVersion] = useState(0)

  useEffect(() => {
    if (!selectedDate) {
      setDailyRoute(null)
      setError('')
      setIsLoading(false)
      return
    }

    const controller = new AbortController()
    let isActive = true

    setIsLoading(true)
    setError('')

    getDailyRoute(selectedDate, controller.signal)
      .then((route) => {
        if (isActive) {
          setDailyRoute(route)
        }
      })
      .catch((requestError: unknown) => {
        if (isActive) {
          setDailyRoute(null)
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

  const totalSamples = stops.reduce(
    (total, stop) => total + stop.samples.length,
    0,
  )

  function refreshRoute() {
    if (!selectedDate || isLoading) {
      return
    }

    setIsLoading(true)
    setRefreshVersion((version) => version + 1)
  }

  return (
    <section className="space-y-5">
      <PageHeader
        title="Orden del día"
        description="Consultá los laboratorios y las muestras asignadas para la fecha seleccionada."
      />

      <div className="flex flex-wrap items-end gap-3">
        <label className="flex max-w-xs flex-col gap-1 text-sm">
          Fecha

          <input
            className="rounded border p-2"
            type="date"
            value={selectedDate}
            onChange={(event) => {
              const newDate = event.target.value

              if (newDate !== selectedDate) {
                setDailyRoute(null)
                setError('')
                setIsLoading(Boolean(newDate))
                setSelectedDate(newDate)
              }
            }}
          />
        </label>

        <Button
          variant="secondary"
          disabled={!selectedDate || isLoading}
          onClick={refreshRoute}
        >
          Actualizar recorrido
        </Button>
      </div>

      {!selectedDate ? (
        <p>Seleccioná una fecha para consultar el recorrido.</p>
      ) : isLoading ? (
        <LoadingRows rows={3} label="Cargando recorrido..." />
      ) : error ? (
        <Alert kind="error">{error}</Alert>
      ) : !dailyRoute?.id ? (
        <p>No tenés un recorrido asignado para esta fecha.</p>
      ) : (
        <>
          <p>
            Provincia: {dailyRoute.province}
            {' · '}
            {stops.length}{' '}
            {stops.length === 1 ? 'parada' : 'paradas'}
            {' · '}
            {totalSamples}{' '}
            {totalSamples === 1 ? 'muestra' : 'muestras'}
          </p>

          {dailyRoute.arrived_at !== null && (
            <Alert kind="success">
              Recorrido entregado en el laboratorio central.
              {' '}
              Fecha y hora de entrega:{' '}
              {formatLogisticsDateTime(dailyRoute.arrived_at)}.
            </Alert>
          )}

          {stops.length === 0 ? (
            <p>
              No hay muestras pendientes de retiro para esta fecha.
            </p>
          ) : (
            <>
              <p className="text-sm text-muted">
                El recorrido tiene un orden establecido.
                Las paradas no se pueden saltear ni reordenar.
              </p>

              <ol className="space-y-3">
                {stops.map((stop) => (
                  <li
                    key={stop.laboratory_id}
                    className="rounded-control bg-panel-2 p-4"
                  >
                    <strong>
                      {stop.position}. {stop.laboratory}
                    </strong>

                    <p>
                      {stop.address}, {stop.province}
                    </p>

                    <p
                      className={`mt-2 text-sm font-medium ${
                        stop.picked_up_at
                          ? 'text-ok'
                          : 'text-warn'
                      }`}
                    >
                      {stop.picked_up_at
                        ? 'Completado'
                        : 'Sin recolectar'}
                    </p>

                    {stop.picked_up_at !== null && (
                      <p className="mt-1 text-sm text-muted">
                        Retiro registrado:{' '}
                        {formatLogisticsDateTime(stop.picked_up_at)}
                      </p>
                    )}

                    <div className="mt-4 border-t pt-3">
                      <h2 className="text-sm font-semibold">
                        Muestras asignadas ({stop.samples.length})
                      </h2>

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
                ))}
              </ol>
            </>
          )}
        </>
      )}
    </section>
  )
}