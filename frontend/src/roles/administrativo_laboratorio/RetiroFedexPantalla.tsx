import { useCallback, useEffect, useState } from 'react'
import { api } from '../../lib/api'
import FedexDateTimePicker from './FedexDateTimePicker'
import { Alert } from '../../components/Alert'
import { Button } from '../../components/Button'
import { Modal } from '../../components/Modal'
import { ErrorState } from '../../components/ErrorState'
import { EmptyState } from '../../components/EmptyState'
import { LoadingRows } from '../../components/Skeleton'
import { PageHeader } from '../../components/PageHeader'

type Batch = {
  id: number
  state: string
  study_count: number
  is_urgent: boolean
  has_permit: boolean
  can_schedule_pickup: boolean
  scheduled_pickup_at: string | null
  collected_at: string | null
  fedex_url: string | null
}

type Shipment = {
  batch_id: number
  scheduled_pickup_at: string
  collected_at: string | null
  status: string
  tracking_url: string
}

const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

function formatDateTime(value: string): string {
  return new Date(value).toLocaleString('es-AR', {
    dateStyle: 'short',
    timeStyle: 'short',
  })
}

export default function RetiroFedexPantalla() {
  const [batches, setBatches] = useState<Batch[]>([])
  const [selectedBatchId, setSelectedBatchId] = useState('')
  const [scheduledAt, setScheduledAt] = useState('')
  const [holidays, setHolidays] = useState<string[]>([])
  const [holidaysLoaded, setHolidaysLoaded] = useState(false)

  const [isLoading, setIsLoading] = useState(true)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [isModalOpen, setIsModalOpen] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  // `isActive` lets the effect ignore the answer when the screen is gone.
  const loadBatches = useCallback(async (isActive: () => boolean = () => true) => {
    try {
      const result = await api<Batch[]>('/logistics/batches')
      if (!isActive()) return
      setBatches(result)
      setError('')
    } catch {
      if (isActive()) setError('No se pudieron consultar los lotes.')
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

  useEffect(() => {
    let active = true

    async function loadHolidays() {
      try {
        const result = await api<string[]>('/logistics/fedex/holidays')

        if (active) {
          setHolidays(result)
          setHolidaysLoaded(true)
        }
      } catch {
        if (active) {
          setHolidaysLoaded(false)
          setError('No se pudo consultar el calendario de días no laborables.')
        }
      }
    }

    void loadHolidays()

    return () => {
      active = false
    }
  }, [])

  const selectedBatch = batches.find((batch) => batch.id === Number(selectedBatchId))

  async function handleSchedule() {
    if (!selectedBatch?.can_schedule_pickup || isSubmitting) {
      return
    }

    if (!holidaysLoaded) {
      setError('No está disponible el calendario de días no laborables.')
      return
    }

    const [datePart, timePart] = scheduledAt.split('T')

    if (!datePart || !timePart) {
      setError('Seleccioná una fecha y un horario.')
      return
    }

    const selectedDate = new Date(`${datePart}T${timePart}:00`)

    if (Number.isNaN(selectedDate.getTime())) {
      setError('Seleccioná una fecha y un horario válidos.')
      return
    }

    setIsSubmitting(true)
    setError('')
    setSuccess('')

    try {
      await api<Shipment>(`/logistics/batches/${selectedBatch.id}/schedule-pickup`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          scheduled_at: selectedDate.toISOString(),
        }),
      })

      setIsModalOpen(false)
      setSuccess('El retiro se programó correctamente.')
      await loadBatches()
    } catch {
      setIsModalOpen(false)
      setError(
        'No se pudo programar el retiro. Verificá que la fecha sea futura, hábil y entre las 9:00 y las 18:00, y que FedEx esté disponible.',
      )
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <section className="space-y-6">
      <PageHeader
        title="Programar retiro con FedEx"
        description="Programá el retiro de lotes autorizados por el Ministerio de Salud."
        actions={
          <Button
            variant="secondary"
            onClick={() => {
              setIsLoading(true)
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
          retrying={isLoading}
          onRetry={() => {
            setIsLoading(true)
            void loadBatches()
          }}
        >
          {error}
        </ErrorState>
      )}

      {success && <Alert kind="success">{success}</Alert>}

      {!isLoading && !error && batches.length === 0 && (
        <EmptyState>No hay lotes disponibles.</EmptyState>
      )}

      {!isLoading && batches.length > 0 && (
        <div className="space-y-4">
          <div className="max-w-xl rounded-card border border-hair bg-panel shadow-card p-5">
            <label htmlFor="fedex-batch" className="block text-sm font-medium">
              Seleccionar lote
            </label>

            <select
              id="fedex-batch"
              value={selectedBatchId}
              onChange={(event) => {
                setSelectedBatchId(event.target.value)
                setError('')
                setSuccess('')
              }}
              className="mt-2 w-full rounded-control bg-panel-2 p-2"
            >
              <option value="">Elegí un lote</option>
              {batches.map((batch) => (
                <option key={batch.id} value={batch.id}>
                  Lote #{batch.id} — {batch.state}
                  {batch.is_urgent ? ' — Pompe urgente' : ''}
                </option>
              ))}
            </select>

            {selectedBatch && (
              <div className="mt-5 space-y-3">
                <p className="text-sm">Estudios: {selectedBatch.study_count}</p>

                <p className="text-sm">Estado: {selectedBatch.state}</p>

                {selectedBatch.is_urgent && (
                  <p className="rounded-lg bg-error-soft p-3 text-sm text-error">
                    Este lote tiene prioridad Pompe urgente.
                  </p>
                )}

                {selectedBatch.can_schedule_pickup ? (
                  <>
                    <label htmlFor="fedex-date" className="block text-sm font-medium">
                      Fecha y hora del retiro
                    </label>

                    <FedexDateTimePicker
                      value={scheduledAt}
                      onChange={setScheduledAt}
                      holidays={holidays}
                      disabled={!holidaysLoaded || isSubmitting}
                    />

                    <p className="text-xs text-muted">
                      Solo días hábiles, de 9:00 a 18:00. Los feriados también están excluidos.
                    </p>

                    <Button
                      onClick={() => setIsModalOpen(true)}

                      disabled={!scheduledAt || !holidaysLoaded || isSubmitting}
                    >
                      Programar retiro
                    </Button>
                  </>
                ) : selectedBatch.state === 'RetiroProgramado' ? (
                  <div className="space-y-2">
                    <p className="text-sm text-brand">El retiro ya está programado.</p>

                    {selectedBatch.scheduled_pickup_at && (
                      <p className="text-sm">
                        Fecha programada: {formatDateTime(selectedBatch.scheduled_pickup_at)}
                      </p>
                    )}

                    {selectedBatch.fedex_url && (
                      <a
                        href={`${API_URL}${selectedBatch.fedex_url}`}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-block text-sm text-brand underline"
                      >
                        Consultar seguimiento simulado
                      </a>
                    )}
                  </div>
                ) : selectedBatch.state === 'EnViajeACorea' ? (
                  <div className="space-y-2">
                    <p className="text-sm text-ok">FedEx retiró el lote. Está en viaje a Corea.</p>

                    {selectedBatch.collected_at && (
                      <p className="text-sm">
                        Retirado el: {formatDateTime(selectedBatch.collected_at)}
                      </p>
                    )}
                  </div>
                ) : (
                  <p className="text-sm text-warn">
                    Este lote no está habilitado para programar su retiro. Debe estar autorizado y
                    contar con el permiso del Ministerio.
                  </p>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      <Modal
        open={isModalOpen && Boolean(selectedBatch)}
        title="Confirmar programación"
        dismissible={!isSubmitting}
        onClose={() => setIsModalOpen(false)}
        actions={
          <>
            <Button
              variant="secondary"
              disabled={isSubmitting}
              onClick={() => setIsModalOpen(false)}
            >
              Cancelar
            </Button>
            <Button loading={isSubmitting} onClick={handleSchedule}>
              {isSubmitting ? 'Programando...' : 'Confirmar retiro'}
            </Button>
          </>
        }
      >
        {selectedBatch && (
          <p>
            ¿Confirmás la programación del retiro del lote #{selectedBatch.id} para la fecha y hora
            seleccionadas?
          </p>
        )}
      </Modal>
    </section>
  )
}
