import { useCallback, useEffect, useRef, useState } from 'react'

import FedexDateTimePicker from './FedexDateTimePicker'

import { Alert } from '../../components/Alert'
import { Button } from '../../components/Button'
import { Modal } from '../../components/Modal'
import { ErrorState } from '../../components/ErrorState'
import { EmptyState } from '../../components/EmptyState'
import { LoadingRows } from '../../components/Skeleton'
import { PageHeader } from '../../components/PageHeader'

import {
  applyFedexShipment,
  buildFedexScheduledAt,
  canScheduleFedexPickup,
  fedexErrorMessage,
  formatBatchState,
  formatLogisticsDateTime,
  getBatches,
  getFedexHolidays,
  getFedexTrackingUrl,
  isFedexRequestPending,
  refreshFedexPickup,
  scheduleFedexPickup,
  type Batch,
} from '../../lib/logistics'

export default function RetiroFedexPantalla() {
  const [batches, setBatches] = useState<Batch[]>([])
  const [selectedBatchId, setSelectedBatchId] = useState('')
  const [scheduledAt, setScheduledAt] = useState('')

  const [holidays, setHolidays] = useState<string[]>([])
  const [holidaysLoaded, setHolidaysLoaded] = useState(false)

  const [isLoading, setIsLoading] = useState(true)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [isRefreshingPickup, setIsRefreshingPickup] = useState(false)
  const [isModalOpen, setIsModalOpen] = useState(false)

  const [loadError, setLoadError] = useState('')
  const [calendarError, setCalendarError] = useState('')
  const [operationError, setOperationError] = useState('')
  const [success, setSuccess] = useState('')

  const [unverifiedBatchIds, setUnverifiedBatchIds] = useState<number[]>([])

  const operationLock = useRef(false)
  const mounted = useRef(false)

  const isBusy = isSubmitting || isRefreshingPickup

  const selectedBatch = batches.find(
    (batch) => batch.id === Number(selectedBatchId),
  )

  const trackingUrl = getFedexTrackingUrl(
    selectedBatch?.fedex_url ?? null,
  )

  const requiresVerification =
    selectedBatch !== undefined &&
    unverifiedBatchIds.includes(selectedBatch.id)

  const canSchedule =
    selectedBatch !== undefined &&
    canScheduleFedexPickup(selectedBatch) &&
    !requiresVerification &&
    holidaysLoaded &&
    !isLoading &&
    !loadError

  const loadBatches = useCallback(
    async (signal?: AbortSignal): Promise<boolean> => {
      if (mounted.current) {
        setIsLoading(true)
        setLoadError('')
      }

      try {
        const result = await getBatches(signal)

        if (!mounted.current || signal?.aborted) {
          return false
        }

        setBatches(result)
        setUnverifiedBatchIds([])

        return true
      } catch {
        if (mounted.current && !signal?.aborted) {
          setLoadError('No se pudieron consultar los lotes.')
        }

        return false
      } finally {
        if (mounted.current && !signal?.aborted) {
          setIsLoading(false)
        }
      }
    },
    [],
  )

  const loadHolidays = useCallback(
    async (signal?: AbortSignal): Promise<void> => {
      try {
        const result = await getFedexHolidays(signal)

        if (!mounted.current || signal?.aborted) {
          return
        }

        setHolidays(result)
        setHolidaysLoaded(true)
        setCalendarError('')
      } catch {
        if (mounted.current && !signal?.aborted) {
          setHolidaysLoaded(false)
          setCalendarError(
            'No se pudo consultar el calendario de días no laborables.',
          )
        }
      }
    },
    [],
  )

  useEffect(() => {
    mounted.current = true

    const controller = new AbortController()

    void loadBatches(controller.signal)
    void loadHolidays(controller.signal)

    return () => {
      mounted.current = false
      controller.abort()
    }
  }, [loadBatches, loadHolidays])

  function handleBatchChange(batchId: string) {
    setSelectedBatchId(batchId)
    setScheduledAt('')
    setOperationError('')
    setSuccess('')
    setIsModalOpen(false)
  }

  async function handleRefresh() {
    if (operationLock.current || isLoading) {
      return
    }

    operationLock.current = true

    try {
      await Promise.all([
        loadBatches(),
        loadHolidays(),
      ])
    } finally {
      operationLock.current = false
    }
  }

  async function handleSchedule() {
    if (
      !selectedBatch ||
      !canSchedule ||
      operationLock.current
    ) {
      return
    }

    let pickupDate: string

    try {
      pickupDate = buildFedexScheduledAt(scheduledAt)
    } catch {
      setOperationError(
        'Seleccioná una fecha y un horario válidos.',
      )
      return
    }

    const batchId = selectedBatch.id

    operationLock.current = true
    setIsSubmitting(true)
    setOperationError('')
    setSuccess('')

    try {
      const shipment = await scheduleFedexPickup(
        batchId,
        pickupDate,
      )

      if (!mounted.current) {
        return
      }

      if (shipment.batch_id !== batchId) {
        throw new Error('Unexpected shipment response')
      }

      setBatches((currentBatches) =>
        currentBatches.map((batch) =>
          applyFedexShipment(batch, shipment),
        ),
      )

      setScheduledAt('')
      setSuccess('El retiro se programó correctamente.')

      await loadBatches()
    } catch (error) {
      if (!mounted.current) {
        return
      }

      setUnverifiedBatchIds((currentIds) =>
        [...new Set([...currentIds, batchId])],
      )

      setOperationError(fedexErrorMessage(error))

      await loadBatches()
    } finally {
      operationLock.current = false

      if (mounted.current) {
        setIsSubmitting(false)
        setIsModalOpen(false)
      }
    }
  }

  async function handleRefreshPickup() {
    if (
      !selectedBatch ||
      selectedBatch.state !== 'RetiroProgramado' ||
      operationLock.current
    ) {
      return
    }

    const batchId = selectedBatch.id

    operationLock.current = true
    setIsRefreshingPickup(true)
    setOperationError('')
    setSuccess('')

    try {
      const shipment = await refreshFedexPickup(batchId)

      if (!mounted.current) {
        return
      }

      if (shipment.batch_id !== batchId) {
        throw new Error('Unexpected shipment response')
      }

      setBatches((currentBatches) =>
        currentBatches.map((batch) =>
          applyFedexShipment(batch, shipment),
        ),
      )

      setSuccess(
        shipment.status === 'Retirado'
          ? 'FedEx confirmó el retiro. El lote y sus estudios están en viaje a Corea.'
          : 'FedEx todavía informa que el retiro está programado.',
      )

      await loadBatches()
    } catch (error) {
      if (!mounted.current) {
        return
      }

      setOperationError(fedexErrorMessage(error))

      await loadBatches()
    } finally {
      operationLock.current = false

      if (mounted.current) {
        setIsRefreshingPickup(false)
      }
    }
  }

  return (
    <section className="space-y-6">
      <PageHeader
        title="Programar retiro con FedEx"
        description="Programá y consultá el retiro de lotes autorizados por el Ministerio de Salud."
        actions={
          <Button
            variant="secondary"
            onClick={() => void handleRefresh()}
            disabled={isLoading || isBusy}
          >
            Actualizar
          </Button>
        }
      />

      {isLoading && (
        <LoadingRows
          rows={3}
          label="Cargando lotes..."
        />
      )}

      {loadError && (
        <ErrorState
          retrying={isLoading}
          onRetry={() => void handleRefresh()}
        >
          {loadError}
        </ErrorState>
      )}

      {calendarError && (
        <Alert kind="error">
          {calendarError}
        </Alert>
      )}

      {operationError && (
        <Alert kind="error">
          {operationError}
        </Alert>
      )}

      {success && (
        <Alert kind="success">
          {success}
        </Alert>
      )}

      {!isLoading &&
        !loadError &&
        batches.length === 0 && (
          <EmptyState>
            No hay lotes disponibles.
          </EmptyState>
        )}

      {!isLoading && batches.length > 0 && (
        <div className="space-y-4">
          <div className="max-w-xl rounded-card border border-hair bg-panel shadow-card p-5">
            <label
              htmlFor="fedex-batch"
              className="block text-sm font-medium"
            >
              Seleccionar lote
            </label>

            <select
              id="fedex-batch"
              value={selectedBatchId}
              disabled={isBusy}
              onChange={(event) =>
                handleBatchChange(event.target.value)
              }
              className="mt-2 w-full rounded-control bg-panel-2 p-2"
            >
              <option value="">
                Elegí un lote
              </option>

              {batches.map((batch) => (
                <option
                  key={batch.id}
                  value={batch.id}
                >
                  Lote #{batch.id} — {formatBatchState(batch.state)}
                  {batch.is_urgent ? ' — Pompe urgente' : ''}
                </option>
              ))}
            </select>

            {selectedBatch && (
              <div className="mt-5 space-y-3">
                <p className="text-sm">
                  Estudios: {selectedBatch.study_count}
                </p>

                <p className="text-sm">
                  Estado: {formatBatchState(selectedBatch.state)}
                </p>

                {selectedBatch.is_urgent && (
                  <p className="rounded-lg bg-error-soft p-3 text-sm text-error">
                    Este lote tiene prioridad Pompe urgente.
                  </p>
                )}

                {requiresVerification ||
                isFedexRequestPending(selectedBatch) ? (
                  <div className="space-y-3">
                    <p className="text-sm text-warn">
                      Existe una solicitud de retiro cuyo resultado
                      todavía no pudo verificarse.
                    </p>

                    <p className="text-sm text-muted">
                      No vuelvas a programar el retiro hasta confirmar
                      si FedEx registró la solicitud.
                    </p>

                    <Button
                      variant="secondary"
                      onClick={() => void handleRefresh()}
                      disabled={isBusy || isLoading}
                    >
                      Actualizar lote
                    </Button>
                  </div>
                ) : selectedBatch.state === 'RetiroProgramado' ? (
                  <div className="space-y-3">
                    <p className="text-sm text-brand">
                      El retiro ya está programado.
                    </p>

                    {selectedBatch.scheduled_pickup_at && (
                      <p className="text-sm">
                        Fecha programada:{' '}
                        {formatLogisticsDateTime(
                          selectedBatch.scheduled_pickup_at,
                        )}
                      </p>
                    )}

                    {trackingUrl && (
                      <a
                        href={trackingUrl}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-block text-sm text-brand underline"
                      >
                        Consultar seguimiento en FedEx
                      </a>
                    )}

                    <div>
                      <Button
                        variant="secondary"
                        loading={isRefreshingPickup}
                        disabled={isBusy || Boolean(loadError)}
                        onClick={() => void handleRefreshPickup()}
                      >
                        Actualizar estado del retiro
                      </Button>
                    </div>
                  </div>
                ) : selectedBatch.state === 'EnViajeACorea' ? (
                  <div className="space-y-3">
                    <p className="text-sm text-ok">
                      FedEx confirmó el retiro.
                      El lote está en viaje a Corea.
                    </p>

                    {selectedBatch.collected_at && (
                      <p className="text-sm">
                        Confirmado el:{' '}
                        {formatLogisticsDateTime(
                          selectedBatch.collected_at,
                        )}
                      </p>
                    )}

                    {trackingUrl && (
                      <a
                        href={trackingUrl}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-block text-sm text-brand underline"
                      >
                        Consultar seguimiento en FedEx
                      </a>
                    )}
                  </div>
                ) : canScheduleFedexPickup(selectedBatch) ? (
                  <>
                    {selectedBatch.fedex_request_status === 'rejected' && (
                      <p className="text-sm text-warn">
                        La solicitud anterior fue rechazada.
                        Podés programar un nuevo retiro.
                      </p>
                    )}

                    <label
                      htmlFor="fedex-date"
                      className="block text-sm font-medium"
                    >
                      Fecha y hora del retiro
                    </label>

                    <FedexDateTimePicker
                      value={scheduledAt}
                      onChange={setScheduledAt}
                      holidays={holidays}
                      disabled={!canSchedule || isBusy}
                    />

                    <p className="text-xs text-muted">
                      Solo días hábiles, de 9:00 a 18:00,
                      en horario argentino.
                      Los feriados están excluidos.
                    </p>

                    <Button
                      onClick={() => setIsModalOpen(true)}
                      disabled={
                        !scheduledAt ||
                        !canSchedule ||
                        isBusy
                      }
                    >
                      Programar retiro
                    </Button>
                  </>
                ) : (
                  <p className="text-sm text-warn">
                    Este lote no está habilitado para programar
                    su retiro. Debe estar autorizado, contener
                    estudios y contar con el permiso del Ministerio.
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

            <Button
              loading={isSubmitting}
              disabled={!canSchedule}
              onClick={() => void handleSchedule()}
            >
              {isSubmitting
                ? 'Programando...'
                : 'Confirmar retiro'}
            </Button>
          </>
        }
      >
        {selectedBatch && (
          <p>
            ¿Confirmás la programación del retiro
            del lote #{selectedBatch.id} para la
            fecha y hora seleccionadas?
          </p>
        )}
      </Modal>
    </section>
  )
}