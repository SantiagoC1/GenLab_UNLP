import { useEffect, useRef, useState } from 'react'
import { Alert } from '../../components/Alert'
import { Button } from '../../components/Button'
import { Modal } from '../../components/Modal'
import { LoadingRows } from '../../components/Skeleton'
import { PageHeader } from '../../components/PageHeader'
import {
  applyDeliveryConfirmation,
  canRegisterDelivery,
  formatLogisticsDateTime,
  getDeliveryStatus,
  getOperationalDate,
  logisticsErrorMessage,
  registerDelivery,
  type DeliveryStatus,
} from '../../lib/logistics'

export default function EntregaDeMuestrasPantalla() {
  const [selectedDate, setSelectedDate] = useState(getOperationalDate)
  const [deliveryStatus, setDeliveryStatus] =
    useState<DeliveryStatus | null>(null)

  const [isLoading, setIsLoading] = useState(true)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [isModalOpen, setIsModalOpen] = useState(false)
  const [requiresRefresh, setRequiresRefresh] = useState(false)
  const [refreshVersion, setRefreshVersion] = useState(0)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  const submissionLock = useRef(false)

  useEffect(() => {
    const controller = new AbortController()
    let isActive = true

    setIsLoading(true)
    setError('')

    getDeliveryStatus(selectedDate, controller.signal)
      .then((status) => {
        if (isActive) {
          setDeliveryStatus(status)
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

  const deliveryAllowed =
    deliveryStatus !== null &&
    !isLoading &&
    !isSubmitting &&
    !requiresRefresh &&
    canRegisterDelivery(deliveryStatus)

  function refreshStatus() {
    if (
      isLoading ||
      isSubmitting ||
      submissionLock.current ||
      isModalOpen
    ) {
      return
    }

    const operationalDate = getOperationalDate()

    setError('')
    setSuccess('')
    setIsLoading(true)

    if (operationalDate !== selectedDate) {
      setDeliveryStatus(null)
      setSelectedDate(operationalDate)
    } else {
      setRefreshVersion((version) => version + 1)
    }
  }

  function openConfirmation() {
    if (!deliveryAllowed || submissionLock.current) {
      return
    }

    setError('')
    setSuccess('')
    setIsModalOpen(true)
  }

  function closeConfirmation() {
    if (!isSubmitting && !submissionLock.current) {
      setIsModalOpen(false)
    }
  }

  async function handleDelivery() {
    if (
      !isModalOpen ||
      !deliveryStatus ||
      !deliveryAllowed ||
      submissionLock.current
    ) {
      return
    }

    const routeDate = deliveryStatus.date

    submissionLock.current = true

    setIsSubmitting(true)
    setError('')
    setSuccess('')

    let deliveryConfirmed = false
    let deliveryError = ''

    try {
      const confirmation = await registerDelivery(routeDate)

      setDeliveryStatus((currentStatus) => {
        if (
          currentStatus === null ||
          currentStatus.date !== routeDate
        ) {
          return currentStatus
        }

        return applyDeliveryConfirmation(
          currentStatus,
          confirmation,
        )
      })

      deliveryConfirmed = true

      setSuccess(
        `La entrega se registró correctamente. Se recibieron ${confirmation.study_count} estudios.`,
      )
    } catch (requestError: unknown) {
      deliveryError = logisticsErrorMessage(requestError)
      setError(deliveryError)
    }

    try {
      const updatedStatus = await getDeliveryStatus(routeDate)

      setDeliveryStatus(updatedStatus)
      setRequiresRefresh(false)

      if (!deliveryConfirmed && updatedStatus.delivered_at) {
        setError('')
        setSuccess(
          'La entrega figura registrada correctamente en el sistema.',
        )
      }
    } catch {
      setRequiresRefresh(true)

      if (deliveryConfirmed) {
        setError(
          'La entrega fue registrada, pero no se pudo actualizar su estado. Actualizá la información antes de continuar.',
        )
      } else {
        setError(
          `${deliveryError} No se pudo verificar el estado actual de la entrega. Actualizá la información antes de volver a intentar.`,
        )
      }
    } finally {
      setIsModalOpen(false)
      setIsSubmitting(false)
      submissionLock.current = false
    }
  }

  return (
    <section className="space-y-5">
      <PageHeader
        title="Entrega de muestras"
        description="Registrá la llegada y entrega de las muestras en el laboratorio central."
        actions={
          <Button
            variant="secondary"
            disabled={
              isLoading ||
              isSubmitting ||
              isModalOpen
            }
            onClick={refreshStatus}
          >
            Actualizar
          </Button>
        }
      />

      {isLoading ? (
        <LoadingRows
          rows={3}
          label="Cargando información de la entrega..."
        />
      ) : !deliveryStatus ? (
        !error && (
          <Alert kind="info">
            No hay información disponible sobre la entrega.
          </Alert>
        )
      ) : deliveryStatus.route_id === null ? (
        <Alert kind="info">
          No tenés un recorrido asignado para hoy.
        </Alert>
      ) : (
        <div className="max-w-2xl space-y-4">
          {deliveryStatus.date !== getOperationalDate() && (
            <Alert kind="info">
              El recorrido corresponde a una fecha anterior.
              Actualizá la información para consultar el día actual.
            </Alert>
          )}

          {requiresRefresh && (
            <Alert kind="info">
              La confirmación está temporalmente deshabilitada
              hasta recuperar el estado actual de la entrega.
            </Alert>
          )}

          <div className="rounded-lg border bg-panel p-5">
            <h2 className="text-lg font-semibold">
              Estado del recorrido
            </h2>

            <p className="mt-3 text-sm text-muted">
              Laboratorios completados
            </p>

            <p className="mt-1 text-xl font-semibold">
              {deliveryStatus.completed_stops} de{' '}
              {deliveryStatus.total_stops}
            </p>

            {deliveryStatus.study_count !== null && (
              <p className="mt-3 text-sm text-muted">
                Estudios asignados: {deliveryStatus.study_count}
              </p>
            )}

            <p
              className={`mt-3 text-sm font-medium ${
                deliveryStatus.delivered_at
                  ? 'text-ok'
                  : deliveryAllowed
                    ? 'text-brand'
                    : 'text-warn'
              }`}
            >
              {deliveryStatus.delivered_at
                ? 'Entrega completada'
                : deliveryStatus.total_stops === 0
                  ? 'Sin muestras para entregar'
                  : deliveryAllowed
                    ? 'Listo para entregar'
                    : deliveryStatus.completed_stops <
                        deliveryStatus.total_stops
                      ? 'Retiro de muestras pendiente'
                      : 'Entrega no habilitada'}
            </p>

            {deliveryStatus.delivered_at && (
              <div className="mt-4 rounded-lg bg-ok-soft p-4">
                <p className="font-medium text-ok">
                  Las muestras fueron entregadas correctamente.
                </p>

                <p className="mt-2 text-sm text-ok">
                  Fecha y hora:{' '}
                  {formatLogisticsDateTime(
                    deliveryStatus.delivered_at,
                  )}
                </p>

                {deliveryStatus.study_count !== null && (
                  <p className="mt-1 text-sm text-ok">
                    Estudios recibidos: {deliveryStatus.study_count}
                  </p>
                )}
              </div>
            )}

            {!deliveryStatus.delivered_at &&
              deliveryStatus.total_stops > 0 && (
                <Button
                  disabled={!deliveryAllowed}
                  onClick={openConfirmation}
                  className="mt-5"
                >
                  Confirmar entrega
                </Button>
              )}
          </div>

          {!deliveryStatus.delivered_at &&
            deliveryStatus.total_stops === 0 && (
              <Alert kind="info">
                No hay muestras pendientes de entrega para hoy.
              </Alert>
            )}

          {!deliveryStatus.delivered_at &&
            deliveryStatus.completed_stops <
              deliveryStatus.total_stops && (
              <p className="text-sm text-muted">
                Para registrar la entrega, primero debés completar
                el retiro de muestras en todos los laboratorios
                del recorrido.
              </p>
            )}
        </div>
      )}

      {error && <Alert kind="error">{error}</Alert>}

      {success && <Alert kind="success">{success}</Alert>}

      <Modal
        open={isModalOpen}
        title="Confirmar entrega de muestras"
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
              disabled={!deliveryAllowed}
              onClick={handleDelivery}
            >
              {isSubmitting
                ? 'Registrando...'
                : 'Confirmar entrega'}
            </Button>
          </>
        }
      >
        {isModalOpen && (
          <div className="space-y-3">
            <p className="text-sm text-muted">
              ¿Confirmás que llegaste al laboratorio central
              y entregaste todas las muestras recolectadas
              durante el recorrido?
            </p>

            {deliveryStatus?.study_count != null && (
              <div className="rounded-lg bg-panel-2 p-4">
                <p className="font-medium">
                  Estudios a entregar: {deliveryStatus.study_count}
                </p>
              </div>
            )}

            <p className="text-sm text-muted">
              Una vez registrada, la entrega no podrá
              confirmarse nuevamente.
            </p>
          </div>
        )}
      </Modal>
    </section>
  )
}