import { useEffect, useState } from 'react'
import { api } from '../../lib/api'
import { LoadingRows } from '../../components/Skeleton'
import { PageHeader } from '../../components/PageHeader'

type RouteSample = {
  sample_id: number
  study_id: number
  volume_ml: number
  taken_at: string
}

type RouteStop = {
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

type DailyRoute = {
  id: number | null
  date: string
  province: string | null
  arrived_at: string | null
  stops: RouteStop[]
}

function getLocalDate(): string {
  const now = new Date()

  const localDate = new Date(
    now.getTime() - now.getTimezoneOffset() * 60000
  )

  return localDate.toISOString().slice(0, 10)
}

export default function DailyRoutePage() {
  const [selectedDate, setSelectedDate] = useState(getLocalDate)
  const [dailyRoute, setDailyRoute] = useState<DailyRoute | null>(null)
  const [error, setError] = useState('')
  const [isLoading, setIsLoading] = useState(true)

  useEffect(() => {
    let isActive = true

    api<DailyRoute>(
      `/logistics/daily-route?date=${encodeURIComponent(selectedDate)}`
    )
      .then((result) => {
        if (isActive) {
          setDailyRoute(result)
          setError('')
        }
      })
      .catch(() => {
        if (isActive) {
          setDailyRoute(null)
          setError('No se pudo cargar el recorrido del día.')
        }
      })
      .finally(() => {
        if (isActive) {
          setIsLoading(false)
        }
      })

    return () => {
      isActive = false
    }
  }, [selectedDate])

  const totalSamples =
    dailyRoute?.stops.reduce(
      (total, stop) => total + stop.samples.length,
      0
    ) ?? 0

  return (
    <section className="space-y-5">
      <PageHeader
        title="Orden del día"
        description="Consultá los laboratorios y las muestras asignadas para la fecha seleccionada."
      />

      <label className="flex max-w-xs flex-col gap-1 text-sm">
        Fecha

        <input
          className="rounded border p-2"
          type="date"
          value={selectedDate}
          onChange={(event) => {
            const newDate = event.target.value

            if (newDate !== selectedDate) {
              setSelectedDate(newDate)
              setIsLoading(true)
            }
          }}
        />
      </label>

      {isLoading ? (
        <LoadingRows rows={3} label="Cargando recorrido..." />
      ) : error ? (
        <p role="alert">{error}</p>
      ) : !dailyRoute?.id ? (
        <p>No tenés un recorrido asignado para esta fecha.</p>
      ) : (
        <>
          <p>
            Provincia: {dailyRoute.province}
            {' · '}
            {dailyRoute.stops.length}{' '}
            {dailyRoute.stops.length === 1
              ? 'parada'
              : 'paradas'}
            {' · '}
            {totalSamples}{' '}
            {totalSamples === 1 ? 'muestra' : 'muestras'}
          </p>

          {dailyRoute.stops.length === 0 ? (
            <p>
              No hay muestras pendientes de retiro
              para esta fecha.
            </p>
          ) : (
            <>
              <p className="text-sm text-muted">
                El recorrido tiene un orden establecido.
                Las paradas no se pueden saltear ni reordenar.
              </p>

              <ol className="space-y-3">
                {dailyRoute.stops.map((stop) => (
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
                                {new Date(
                                  sample.taken_at
                                ).toLocaleString('es-AR')}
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