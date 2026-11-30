import { useCallback, useEffect, useState } from 'react'
import { api } from '../../lib/api'

type Batch = {
  id: number
  state: string
  study_count: number
  is_urgent: boolean
  closed_at: string | null
  authorized_at: string | null
  has_csv: boolean
  has_permit: boolean
  authorization_error: string | null
  can_schedule_pickup: boolean
}

const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

function formatDateTime(value: string): string {
  return new Date(value).toLocaleString('es-AR', {
    dateStyle: 'short',
    timeStyle: 'short',
  })
}

function getStatusClasses(state: string): string {
  if (state === 'Autorizado') {
    return 'bg-ok-soft text-ok'
  }

  if (state === 'Cerrado') {
    return 'bg-warn-soft text-warn'
  }

  return 'bg-panel-2 text-ink'
}

export default function LotesPantalla() {
  const [batches, setBatches] = useState<Batch[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState('')

  // `isActive` lets the effect ignore the answer when the screen is gone.
  const loadBatches = useCallback(async (isActive: () => boolean = () => true) => {
    try {
      const result = await api<Batch[]>('/logistics/batches')
      if (isActive()) setBatches(result)
    } catch {
      if (isActive()) setError('No se pudo cargar la información de los lotes.')
    } finally {
      if (isActive()) setIsLoading(false)
    }
  }, [])

  useEffect(() => {
    let active = true

    async function start() {
      await loadBatches(() => active)
    }

    void start()

    return () => {
      active = false
    }
  }, [loadBatches])

  return (
    <section className="space-y-6 p-6">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">Lotes de estudios</h1>

          <p className="mt-1 text-sm text-muted">
            Consultá el estado de los lotes y sus autorizaciones del Ministerio de Salud.
          </p>
        </div>

        <button
          type="button"
          onClick={() => {
            setIsLoading(true)
            setError('')
            void loadBatches()
          }}
          disabled={isLoading}
          className="rounded-lg border border-line px-4 py-2 text-sm font-medium hover:bg-panel-2 disabled:opacity-50"
        >
          Actualizar
        </button>
      </header>

      {isLoading && <p role="status">Cargando lotes...</p>}

      {error && (
        <p role="alert" className="text-sm text-error">
          {error}
        </p>
      )}

      {!isLoading && !error && batches.length === 0 && (
        <div className="rounded-lg border bg-panel p-6">
          <p className="text-muted">Todavía no se registraron lotes de estudios.</p>
        </div>
      )}

      {!isLoading && batches.length > 0 && (
        <div className="grid gap-4">
          {batches.map((batch) => (
            <article key={batch.id} className="rounded-xl border bg-panel p-5 shadow-sm">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h2 className="text-lg font-semibold">Lote #{batch.id}</h2>
                  {batch.is_urgent && (
                    <span className="mt-2 inline-flex rounded-full bg-error-soft px-3 py-1 text-xs font-semibold text-error">
                      Pompe urgente
                    </span>
                  )}
                  <p className="mt-1 text-sm text-muted">{batch.study_count} de 10 estudios</p>
                </div>

                <span
                  className={`rounded-full px-3 py-1 text-xs font-medium ${getStatusClasses(batch.state)}`}
                >
                  {batch.state}
                </span>
              </div>

              <div className="mt-4 space-y-2 text-sm text-muted">
                {batch.is_urgent && (
                  <p className="rounded-lg border border-danger-line bg-error-soft p-3 text-sm text-error">
                    Este lote se cerró anticipadamente porque contiene un estudio con prioridad
                    Pompe urgente. Requiere el permiso del Ministerio de Salud y atención
                    prioritaria para programar su retiro.
                  </p>
                )}

                {batch.closed_at && <p>Cierre: {formatDateTime(batch.closed_at)}</p>}

                {batch.closed_at && <p>Cierre: {formatDateTime(batch.closed_at)}</p>}

                {batch.authorized_at && <p>Autorización: {formatDateTime(batch.authorized_at)}</p>}

                {batch.state === 'Abierto' && (
                  <p>El lote continúa recibiendo estudios. Se cerrará al completar 10.</p>
                )}

                {batch.state === 'Cerrado' && (
                  <p className="text-warn">
                    El lote está cerrado, pero todavía no cuenta con un permiso del Ministerio.
                  </p>
                )}

                {batch.state === 'Autorizado' && (
                  <p className="text-ok">
                    El Ministerio devolvió un permiso simulado. El lote cumple la condición de
                    autorización para programar su retiro.
                  </p>
                )}

                {batch.authorization_error && (
                  <p role="alert" className="text-error">
                    {batch.authorization_error}
                  </p>
                )}
              </div>

              {(batch.has_csv || batch.has_permit) && (
                <div className="mt-5 flex flex-wrap gap-3 border-t pt-4">
                  {batch.has_csv && (
                    <a
                      href={`${API_URL}/logistics/batches/${batch.id}/csv`}
                      download
                      className="rounded-lg border border-line px-4 py-2 text-sm font-medium text-ink hover:bg-panel-2"
                    >
                      Descargar CSV
                    </a>
                  )}

                  {batch.has_permit && (
                    <a
                      href={`${API_URL}/logistics/batches/${batch.id}/permit`}
                      download
                      className="rounded-lg bg-brand px-4 py-2 text-sm font-medium text-white hover:bg-brand-strong"
                    >
                      Descargar permiso PDF
                    </a>
                  )}
                </div>
              )}
            </article>
          ))}
        </div>
      )}
    </section>
  )
}
