import { useNavigate, useSearchParams } from 'react-router-dom'
import { Alert } from '../../components/Alert'
import { Button } from '../../components/Button'
import { PageContainer } from '../../components/PageContainer'
import { PageHeader } from '../../components/PageHeader'
import { LoadingBlock } from '../../components/Skeleton'
import { errorMessage } from '../../lib/api'
import {
  navigation,
  useConfirmarPago,
  useConsultarPago,
  useIrAPagarConMercadoPago,
} from '../../lib/mercadopago'
import { useMisEstudios } from '../../lib/presupuesto'
import { ResultadoDelPago } from './ResultadoDelPago'

const PAGAR_DE_NUEVO = '/paciente/pagar-con-mercadopago'

/** Mercado Pago manda el id del pago en `payment_id` (o en `collection_id`); a veces dice "null". */
function idDelPago(params: URLSearchParams): string | null {
  const id = params.get('payment_id') ?? params.get('collection_id')
  return id && id !== 'null' ? id : null
}

/** Mercado Pago also sends the reference of the payment (`genlab-study-<id>`) when it can. */
function idDelEstudio(params: URLSearchParams): number | null {
  const encontrado = /^genlab-study-(\d+)$/.exec(params.get('external_reference') ?? '')
  return encontrado ? Number(encontrado[1]) : null
}

/**
 * A donde vuelve el paciente desde Mercado Pago: se confirma el pago por su id (no hay avisos de
 * Mercado Pago hacia un servidor de desarrollo) y se muestra el resultado.
 */
export default function PagoResultadoPantalla() {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const paymentId = idDelPago(params)
  const confirmacion = useConfirmarPago(paymentId)
  const estudios = useMisEstudios()
  const consultar = useConsultarPago()
  const pagar = useIrAPagarConMercadoPago()

  // Without a payment id (Mercado Pago may leave it out for a pending or cash payment) the study
  // is found by its reference, or it is the only one the patient can still pay.
  const pagables = (estudios.data ?? []).filter(
    (e) => e.estado === 'Creado' && e.importe_usd !== null && e.cobertura === null,
  )
  const estudioId = idDelEstudio(params) ?? (pagables.length === 1 ? pagables[0].id : null)

  // "Reintentar el pago" goes straight to the checkout.
  const reintentar = (id: number) =>
    pagar.mutate(id, { onSuccess: (checkout) => navigation.go(checkout.init_point) })

  return (
    <PageContainer>
      <PageHeader title="Resultado del pago" reference="Escenarios 13 y 14 · M4-RF5" />

      {paymentId === null && !consultar.data && (
        <div className="space-y-3">
          <Alert kind="warning">
            No recibimos el pago. Si pagaste, consultá tu pago: Mercado Pago puede tardar en
            avisarnos, sobre todo si pagaste en efectivo o quedó pendiente.
          </Alert>
          {consultar.isError && <Alert kind="error">{errorMessage(consultar.error)}</Alert>}
          <div className="flex flex-wrap gap-3">
            {estudioId !== null ? (
              <Button onClick={() => consultar.mutate(estudioId)} loading={consultar.isPending}>
                Ya pagué, consultar mi pago
              </Button>
            ) : (
              <Button onClick={() => navigate(PAGAR_DE_NUEVO)}>Ir a pagar con Mercado Pago</Button>
            )}
            <Button variant="secondary" onClick={() => navigate(PAGAR_DE_NUEVO)}>
              Volver a intentar el pago
            </Button>
          </div>
        </div>
      )}
      {paymentId === null && consultar.data && estudioId !== null && (
        <ResultadoDelPago
          pago={consultar.data}
          onReintentar={() => reintentar(estudioId)}
          reintentando={pagar.isPending}
          onConsultar={() => consultar.mutate(estudioId)}
          consultando={consultar.isPending}
          onVerEstudios={() => navigate('/paciente/estudios')}
        />
      )}
      {pagar.isError && <Alert kind="error">{errorMessage(pagar.error)}</Alert>}

      {paymentId !== null && confirmacion.isPending && (
        <LoadingBlock label="Confirmando tu pago con Mercado Pago…" />
      )}

      {confirmacion.isError && (
        <div className="space-y-3">
          <Alert kind="error">{errorMessage(confirmacion.error)}</Alert>
          <div className="flex flex-wrap gap-3">
            <Button variant="secondary" onClick={() => void confirmacion.refetch()}>
              Reintentar
            </Button>
            <Button variant="secondary" onClick={() => navigate('/paciente/estudios')}>
              Ir a mis estudios
            </Button>
          </div>
        </div>
      )}

      {confirmacion.data && (
        <ResultadoDelPago
          pago={confirmacion.data}
          onReintentar={() => reintentar(confirmacion.data.estudio_id)}
          reintentando={pagar.isPending}
          onConsultar={() => void confirmacion.refetch()}
          consultando={confirmacion.isFetching}
          onVerEstudios={() => navigate('/paciente/estudios')}
        />
      )}
    </PageContainer>
  )
}
