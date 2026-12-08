import { useEffect, useRef, useState } from 'react'
import { Alert } from '../../components/Alert'
import { Badge, type BadgeTone } from '../../components/Badge'
import { Card } from '../../components/Card'
import { Button } from '../../components/Button'
import { ErrorState } from '../../components/ErrorState'
import { EmptyState } from '../../components/EmptyState'
import { LoadingRows } from '../../components/Skeleton'
import { PageHeader } from '../../components/PageHeader'
import { BatchStudies } from '../../components/BatchStudies'
import {
  getBatches,
  formatBatchState,
  formatBatchClosureReason,
  formatLogisticsDateTime,
  logisticsErrorMessage,
  authorizeBatch,
  canAuthorizeBatch,
  isBatchAuthorizationPending,
  applyBatchAuthorization,
  downloadBatchDocument,
  ministryErrorMessage,
  type Batch,
  type BatchState,
  type BatchDocumentType,
} from '../../lib/logistics'

function getStatusTone(state: BatchState): BadgeTone {
  switch (state) {
    case 'Autorizado':
    case 'RetiroProgramado':
    case 'EnViajeACorea':
      return 'ok'

    case 'Cerrado':
      return 'warn'

    default:
      return 'neutral'
  }
}

export default function LotesPantalla() {
  const [batches, setBatches] = useState<Batch[]>([])
  const [expandedBatchIds, setExpandedBatchIds] =
    useState<number[]>([])

  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState('')
  const [refreshVersion, setRefreshVersion] = useState(0)

  const [authorizingBatchIds, setAuthorizingBatchIds] =
    useState<number[]>([])

  const [downloadingDocuments, setDownloadingDocuments] =
    useState<string[]>([])

  const [operationErrors, setOperationErrors] =
    useState<Record<number, string>>({})

  const [operationMessages, setOperationMessages] =
    useState<Record<number, string>>({})

  const authorizationLocks = useRef(new Set<number>())
  const downloadLocks = useRef(new Set<string>())

  const hasPendingAuthorizations = batches.some(
    isBatchAuthorizationPending,
  )

  useEffect(() => {
    const controller = new AbortController()
    let isActive = true

    setIsLoading(true)
    setError('')

    getBatches(controller.signal)
      .then((result) => {
        if (!isActive) return

        setBatches(result)

        setExpandedBatchIds((currentIds) =>
          currentIds.filter((id) =>
            result.some((batch) => batch.id === id),
          ),
        )
      })
      .catch((requestError: unknown) => {
        if (isActive) {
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
  }, [refreshVersion])

  useEffect(() => {
    if (
      !hasPendingAuthorizations ||
      isLoading ||
      authorizingBatchIds.length > 0
    ) {
      return
    }

    const controller = new AbortController()
    let isActive = true

    const timeout = window.setTimeout(async () => {
      try {
        const result = await getBatches(controller.signal)

        if (isActive) {
          setBatches(result)
        }
      } catch (requestError) {
        if (isActive) {
          setError(
            logisticsErrorMessage(requestError),
          )
        }
      }
    }, 2000)

    return () => {
      isActive = false
      window.clearTimeout(timeout)
      controller.abort()
    }
  }, [
    batches,
    hasPendingAuthorizations,
    isLoading,
    authorizingBatchIds.length,
    refreshVersion,
  ])

  function refreshBatches() {
    if (
      isLoading ||
      authorizationLocks.current.size > 0
    ) {
      return
    }

    setIsLoading(true)
    setError('')
    setRefreshVersion((version) => version + 1)
  }

  function toggleBatchStudies(batchId: number) {
    setExpandedBatchIds((currentIds) =>
      currentIds.includes(batchId)
        ? currentIds.filter((id) => id !== batchId)
        : [...currentIds, batchId],
    )
  }

  function clearOperationFeedback(batchId: number) {
    setOperationErrors((current) => ({
      ...current,
      [batchId]: '',
    }))

    setOperationMessages((current) => ({
      ...current,
      [batchId]: '',
    }))
  }

  async function handleAuthorization(batch: Batch) {
    if (
      isLoading ||
      !canAuthorizeBatch(batch) ||
      authorizationLocks.current.has(batch.id)
    ) {
      return
    }

    authorizationLocks.current.add(batch.id)

    setAuthorizingBatchIds((current) => [
      ...current,
      batch.id,
    ])

    clearOperationFeedback(batch.id)

    try {
      const authorization = await authorizeBatch(
        batch.id,
      )

      setBatches((current) =>
        current.map((item) =>
          applyBatchAuthorization(
            item,
            authorization,
          ),
        ),
      )

      setOperationMessages((current) => ({
        ...current,
        [batch.id]:
          'El Ministerio de Salud autorizó el lote correctamente.',
      }))
    } catch (requestError) {
      setOperationErrors((current) => ({
        ...current,
        [batch.id]:
          ministryErrorMessage(requestError),
      }))
    } finally {
      authorizationLocks.current.delete(batch.id)

      setAuthorizingBatchIds((current) =>
        current.filter((id) => id !== batch.id),
      )

      if (authorizationLocks.current.size === 0) {
        setRefreshVersion((version) => version + 1)
      }
    }
  }

  async function handleDocumentDownload(
    batchId: number,
    documentType: BatchDocumentType,
  ) {
    const downloadKey =
      `${batchId}-${documentType}`

    if (downloadLocks.current.has(downloadKey)) {
      return
    }

    downloadLocks.current.add(downloadKey)

    setDownloadingDocuments((current) => [
      ...current,
      downloadKey,
    ])

    setOperationErrors((current) => ({
      ...current,
      [batchId]: '',
    }))

    try {
      await downloadBatchDocument(
        batchId,
        documentType,
      )
    } catch (requestError) {
      setOperationErrors((current) => ({
        ...current,
        [batchId]:
          ministryErrorMessage(requestError),
      }))
    } finally {
      downloadLocks.current.delete(downloadKey)

      setDownloadingDocuments((current) =>
        current.filter(
          (key) => key !== downloadKey,
        ),
      )
    }
  }

  return (
    <section className="space-y-6">
      <PageHeader
        title="Lotes de estudios"
        description="Consultá los lotes, sus estudios y el estado de sus autorizaciones."
        actions={
          <Button
            variant="secondary"
            onClick={refreshBatches}
            disabled={
              isLoading ||
              authorizingBatchIds.length > 0
            }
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

      {error && (
        <ErrorState
          retryLabel="Reintentar"
          retrying={isLoading}
          onRetry={refreshBatches}
        >
          {error}
        </ErrorState>
      )}

      {!isLoading && !error && batches.length === 0 && (
        <EmptyState>
          Todavía no se registraron lotes de estudios.
          Los lotes se generan automáticamente cuando las
          muestras llegan al laboratorio central.
        </EmptyState>
      )}

      {!isLoading && !error && batches.length > 0 && (
        <div className="grid gap-4">
          {batches.map((batch) => {
            const isExpanded = expandedBatchIds.includes(
              batch.id,
            )

            const isAuthorizing =
              authorizingBatchIds.includes(batch.id) ||
              isBatchAuthorizationPending(batch)

            const isDownloadingCsv =
              downloadingDocuments.includes(
                `${batch.id}-csv`,
              )

            const isDownloadingPermit =
              downloadingDocuments.includes(
                `${batch.id}-permit`,
              )

            const progress = Math.min(
              (batch.study_count / 10) * 100,
              100,
            )

            return (
              <Card key={batch.id}>
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h2 className="text-lg font-semibold">
                      Lote #{batch.id}
                    </h2>

                    {batch.is_urgent && (
                      <span className="mt-2 inline-flex">
                        <Badge tone="error">
                          Pompe urgente
                        </Badge>
                      </span>
                    )}

                    <p className="mt-2 text-sm text-muted">
                      {batch.study_count} de 10 estudios
                    </p>
                  </div>

                  <Badge tone={getStatusTone(batch.state)}>
                    {isAuthorizing
                      ? 'En evaluación'
                      : formatBatchState(batch.state)}
                  </Badge>
                </div>

                <div
                  className="mt-3 h-2 overflow-hidden rounded-full bg-panel-2"
                  role="progressbar"
                  aria-label="Capacidad del lote"
                  aria-valuemin={0}
                  aria-valuemax={10}
                  aria-valuenow={Math.min(
                    batch.study_count,
                    10,
                  )}
                >
                  <div
                    className="h-full rounded-full bg-brand-solid"
                    style={{ width: `${progress}%` }}
                  />
                </div>

                <div className="mt-4 space-y-2 text-sm text-muted">
                  <p>
                    Creación:{' '}
                    {formatLogisticsDateTime(
                      batch.created_at,
                    )}
                  </p>

                  {batch.closed_at && (
                    <p>
                      Cierre:{' '}
                      {formatLogisticsDateTime(
                        batch.closed_at,
                      )}
                    </p>
                  )}

                  {batch.closure_reason && (
                    <p>
                      Motivo de cierre:{' '}
                      {formatBatchClosureReason(
                        batch.closure_reason,
                      )}
                    </p>
                  )}

                  {batch.authorized_at && (
                    <p>
                      Autorización:{' '}
                      {formatLogisticsDateTime(
                        batch.authorized_at,
                      )}
                    </p>
                  )}

                  {batch.scheduled_pickup_at && (
                    <p>
                      Retiro programado:{' '}
                      {formatLogisticsDateTime(
                        batch.scheduled_pickup_at,
                      )}
                    </p>
                  )}

                  {batch.collected_at && (
                    <p>
                      Retiro confirmado:{' '}
                      {formatLogisticsDateTime(
                        batch.collected_at,
                      )}
                    </p>
                  )}

                  {batch.closure_reason ===
                    'pompe_urgent' && (
                    <Alert kind="info">
                      Este lote se cerró anticipadamente
                      debido a la llegada de un estudio
                      con prioridad Pompe urgente.
                    </Alert>
                  )}

                  {batch.state === 'Abierto' && (
                    <p>
                      El lote continúa recibiendo estudios.
                      Se cerrará al completar 10 estudios
                      o al recibir un estudio con prioridad
                      Pompe urgente.
                    </p>
                  )}

                  {batch.state === 'Cerrado' &&
                    !isAuthorizing && (
                      <p className="text-warn">
                        El lote está cerrado y pendiente
                        de autorización del Ministerio
                        de Salud.
                      </p>
                    )}

                  {isAuthorizing && (
                    <div
                      className="flex items-center gap-3 rounded-lg bg-panel-2 p-4"
                      role="status"
                      aria-live="polite"
                      aria-busy="true"
                    >
                      <span
                        className="h-5 w-5 shrink-0 animate-spin rounded-full border-2 border-current border-r-transparent"
                        aria-hidden="true"
                      />

                      <div>
                        <p className="font-semibold">
                          El Ministerio de Salud está
                          evaluando el archivo...
                        </p>

                        <p className="mt-1 text-sm text-muted">
                          Esperá mientras se procesa
                          la solicitud de autorización.
                        </p>
                      </div>
                    </div>
                  )}

                  {batch.state === 'Autorizado' && (
                    <p className="text-ok">
                      El lote cuenta con la autorización
                      del Ministerio de Salud.
                    </p>
                  )}

                  {batch.state === 'RetiroProgramado' && (
                    <p className="text-ok">
                      El retiro del lote está programado.
                    </p>
                  )}

                  {batch.state === 'EnViajeACorea' && (
                    <p className="text-ok">
                      El lote fue retirado y se encuentra
                      en viaje a Corea.
                    </p>
                  )}

                  {batch.authorization_error &&
                    !isAuthorizing &&
                    !operationErrors[batch.id] && (
                      <Alert kind="error">
                        {batch.authorization_error}
                      </Alert>
                    )}

                  {operationErrors[batch.id] && (
                    <Alert kind="error">
                      {operationErrors[batch.id]}
                    </Alert>
                  )}

                  {operationMessages[batch.id] && (
                    <Alert kind="success">
                      {operationMessages[batch.id]}
                    </Alert>
                  )}
                </div>

                <div className="mt-5 flex flex-wrap gap-3 border-t pt-4">
                  <Button
                    variant="secondary"
                    onClick={() =>
                      toggleBatchStudies(batch.id)
                    }
                    aria-expanded={isExpanded}
                  >
                    {isExpanded
                      ? 'Ocultar estudios'
                      : 'Ver estudios'}
                  </Button>

                  {batch.state === 'Cerrado' && (
                    <Button
                      onClick={() =>
                        void handleAuthorization(batch)
                      }
                      disabled={
                        isAuthorizing ||
                        !canAuthorizeBatch(batch)
                      }
                    >
                      {isAuthorizing
                        ? 'Evaluando archivo...'
                        : 'Solicitar autorización'}
                    </Button>
                  )}

                  {batch.authorized_at &&
                    batch.has_csv && (
                      <Button
                        variant="secondary"
                        disabled={isDownloadingCsv}
                        onClick={() =>
                          void handleDocumentDownload(
                            batch.id,
                            'csv',
                          )
                        }
                      >
                        {isDownloadingCsv
                          ? 'Descargando CSV...'
                          : 'Descargar CSV'}
                      </Button>
                    )}

                  {batch.authorized_at &&
                    batch.has_permit && (
                      <Button
                        variant="secondary"
                        disabled={isDownloadingPermit}
                        onClick={() =>
                          void handleDocumentDownload(
                            batch.id,
                            'permit',
                          )
                        }
                      >
                        {isDownloadingPermit
                          ? 'Descargando permiso...'
                          : 'Descargar permiso PDF'}
                      </Button>
                    )}
                </div>

                {isExpanded && (
                  <div className="mt-4 border-t pt-4">
                    <BatchStudies
                      key={`${batch.id}-${refreshVersion}`}
                      batchId={batch.id}
                    />
                  </div>
                )}
              </Card>
            )
          })}
        </div>
      )}
    </section>
  )
}