import { useEffect, useState } from 'react'
import { api } from '../../lib/api'
import { Alert } from '../../components/Alert'
import { Button } from '../../components/Button'
import { Modal } from '../../components/Modal'
import { LoadingRows } from '../../components/Skeleton'
import { PageHeader } from '../../components/PageHeader'

type DeliveryStatus = {
  route_id: number
  date: string
  total_stops: number
  completed_stops: number
  can_deliver: boolean
  delivered_at: string | null
  study_count: number | null
}

type DeliveryResponse = {
  route_id: number
  date: string
  delivered_at: string
  study_count: number
  batch_ids: number[]
}

function getLocalDate(): string {
  const now = new Date()

  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10)
}

function formatDateTime(value: string): string {
  return new Date(value).toLocaleString('es-AR', {
    dateStyle: 'short',
    timeStyle: 'short',
  })
}

export default function EntregaDeMuestrasPantalla() {
  const [selectedDate] = useState(getLocalDate)
  const [deliveryStatus, setDeliveryStatus] = useState<DeliveryStatus | null>(null)

  const [isLoading, setIsLoading] = useState(true)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [isModalOpen, setIsModalOpen] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  async function loadStatus() {
    const status = await api<DeliveryStatus>(
      `/logistics/delivery/status?date=${encodeURIComponent(selectedDate)}`,
    )

    setDeliveryStatus(status)
  }

  useEffect(() => {
    let isActive = true

    api<DeliveryStatus>(`/logistics/delivery/status?date=${encodeURIComponent(selectedDate)}`)
      .then((status) => {
        if (isActive) {
          setDeliveryStatus(status)
        }
      })
      .catch(() => {
        if (isActive) {
          setError('No se pudo consultar el estado de la entrega.')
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

  async function handleDelivery() {
    if (!deliveryStatus?.can_deliver || isSubmitting) {
      return
    }

    setIsSubmitting(true)
    setError('')
    setSuccess('')

    try {
      const result = await api<DeliveryResponse>(
        `/logistics/delivery?date=${encodeURIComponent(selectedDate)}`,
        { method: 'POST' },
      )

      setIsModalOpen(false)

      setSuccess(
        `La entrega se registró correctamente. Se recibieron ${result.study_count} estudios.`,
      )

      try {
        await loadStatus()
      } catch {
        setError('La entrega se registró, pero no se pudo actualizar su estado. Recargá la página.')
      }
    } catch {
      setIsModalOpen(false)
      setError(
        'No se pudo registrar la entrega. Verificá el estado del recorrido antes de volver a intentarlo.',
      )

      try {
        await loadStatus()
      } catch {
        // Preserve the original error message.
      }
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <section className="space-y-5 p-6">
      <header>
        <PageHeader title="Entrega de muestras" />

        <p className="text-sm text-muted">
          Registrá la llegada y entrega de las muestras en el laboratorio central.
        </p>
      </header>

      {isLoading ? (
        <LoadingRows rows={3} label="Cargando información de la entrega..." />
      ) : deliveryStatus ? (
        <div className="max-w-2xl space-y-4">
          <div className="rounded-lg border bg-panel p-5">
            <h2 className="text-lg font-semibold">Estado del recorrido</h2>

            <p className="mt-3 text-sm text-muted">Laboratorios completados</p>

            <p className="mt-1 text-xl font-semibold">
              {deliveryStatus.completed_stops} de {deliveryStatus.total_stops}
            </p>

            <p
              className={`mt-3 text-sm font-medium ${
                deliveryStatus.delivered_at
                  ? 'text-ok'
                  : deliveryStatus.can_deliver
                    ? 'text-brand'
                    : 'text-warn'
              }`}
            >
              {deliveryStatus.delivered_at
                ? 'Entrega completada'
                : deliveryStatus.can_deliver
                  ? 'Listo para entregar'
                  : 'Retiro de muestras pendiente'}
            </p>

            {deliveryStatus.delivered_at && (
              <div className="mt-4 rounded-lg bg-ok-soft p-4">
                <p className="font-medium text-ok">Las muestras fueron entregadas correctamente.</p>

                <p className="mt-2 text-sm text-ok">
                  Fecha y hora: {formatDateTime(deliveryStatus.delivered_at)}
                </p>

                <p className="mt-1 text-sm text-ok">
                  Estudios recibidos: {deliveryStatus.study_count}
                </p>
              </div>
            )}

            {!deliveryStatus.delivered_at && (
              <Button
                disabled={!deliveryStatus.can_deliver}
                onClick={() => setIsModalOpen(true)}

                className="mt-5"
              >
                Confirmar entrega
              </Button>
            )}
          </div>

          {!deliveryStatus.can_deliver && !deliveryStatus.delivered_at && (
            <p className="text-sm text-muted">
              Para registrar la entrega, primero debés completar el retiro de muestras en todos los
              laboratorios del recorrido.
            </p>
          )}
        </div>
      ) : null}

      {error && <Alert kind="error">{error}</Alert>}

      {success && <Alert kind="success">{success}</Alert>}

      <Modal
        open={Boolean(isModalOpen)}
        title="Confirmar entrega de muestras"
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

            <Button disabled={isSubmitting} onClick={handleDelivery}>
              {isSubmitting ? 'Registrando...' : 'Confirmar entrega'}
            </Button>
          </>
        }
      >
        {isModalOpen && (
          <div className="space-y-3">
            <p className="text-sm text-muted">
              ¿Confirmás que llegaste al laboratorio central y entregaste todas las muestras
              recolectadas durante el recorrido?
            </p>

            <p className="text-sm text-muted">
              Una vez registrada, la entrega no podrá confirmarse nuevamente.
            </p>
          </div>
        )}
      </Modal>
    </section>
  )
}
