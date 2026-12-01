import { useCallback, useEffect, useState } from 'react'
import { api } from '../../lib/api'
import { Alert } from '../../components/Alert'
import { Badge, type BadgeTone } from '../../components/Badge'
import { Card } from '../../components/Card'
import { Button } from '../../components/Button'
import { ErrorState } from '../../components/ErrorState'
import { EmptyState } from '../../components/EmptyState'
import { LoadingRows } from '../../components/Skeleton'
import { PageHeader } from '../../components/PageHeader'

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

function getStatusTone(state: string): BadgeTone {
  if (state === 'Autorizado') return 'ok'
  if (state === 'Cerrado') return 'warn'
  return 'neutral'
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
    <section className="space-y-6">
      <PageHeader
        title="Lotes de estudios"
        description="Consultá el estado de los lotes y sus autorizaciones del Ministerio de Salud."
        actions={
          <Button
            variant="secondary"
            onClick={() => {
              setIsLoading(true)
              setError('')
              void loadBatches()
            }}
            disabled={isLoading}
          >
            Actualizar
          </Button>
        }
      />

      {isLoading && <LoadingRows rows={3} label="Cargando lotes..." />}

      {error && (
        <ErrorState
          retryLabel="Reintentar"
          retrying={isLoading}
          onRetry={() => {
            setIsLoading(true)
            setError('')
            void loadBatches()
          }}
        >
          {error}
        </ErrorState>
      )}

      {!isLoading && !error && batches.length === 0 && (
        <EmptyState>
          Todavía no se registraron lotes de estudios. Aparecen acá cuando un lote se cierra.
        </EmptyState>
      )}

      {!isLoading && batches.length > 0 && (
        <div className="grid gap-4">
          {batches.map((batch) => (
            <Card key={batch.id}>
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h2 className="text-lg font-semibold">Lote #{batch.id}</h2>
                  {batch.is_urgent && (
                    <span className="mt-2 inline-flex">
                      <Badge tone="error">Pompe urgente</Badge>
                    </span>
                  )}
                  <p className="mt-1 text-sm text-muted">{batch.study_count} de 10 estudios</p>
                </div>

                <Badge tone={getStatusTone(batch.state)}>{batch.state}</Badge>
              </div>

              <div className="mt-4 space-y-2 text-sm text-muted">
                {batch.is_urgent && (
                  <Alert kind="error">
                    Este lote se cerró anticipadamente porque contiene un estudio con prioridad
                    Pompe urgente. Requiere el permiso del Ministerio de Salud y atención
                    prioritaria para programar su retiro.
                  </Alert>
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
                  <Alert kind="error">{batch.authorization_error}</Alert>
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
                      className="rounded-lg bg-brand-solid px-4 py-2 text-sm font-medium text-on-brand hover:bg-brand-hover"
                    >
                      Descargar permiso PDF
                    </a>
                  )}
                </div>
              )}
            </Card>
          ))}
        </div>
      )}
    </section>
  )
}
