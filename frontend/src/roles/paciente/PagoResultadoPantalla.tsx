import { useNavigate, useSearchParams } from 'react-router-dom'
import { Alert } from '../../components/Alert'
import { Button } from '../../components/Button'
import { PageContainer } from '../../components/PageContainer'
import { PageHeader } from '../../components/PageHeader'
import { LoadingBlock } from '../../components/Skeleton'
import { errorMessage } from '../../lib/api'
import { useConfirmarPago } from '../../lib/mercadopago'
import { ResultadoDelPago } from './ResultadoDelPago'

const PAGAR_DE_NUEVO = '/paciente/pagar-con-mercadopago'

/** Mercado Pago manda el id del pago en `payment_id` (o en `collection_id`); a veces dice "null". */
function idDelPago(params: URLSearchParams): string | null {
  const id = params.get('payment_id') ?? params.get('collection_id')
  return id && id !== 'null' ? id : null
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

  return (
    <PageContainer>
      <PageHeader title="Resultado del pago" reference="Escenarios 13 y 14 · M4-RF5" />

      {paymentId === null && (
        <div className="space-y-3">
          <Alert kind="warning">
            No se realizó el pago: no recibimos ningún pago de Mercado Pago. No se te cobró nada y
            tu estudio sigue sin pagar.
          </Alert>
          <Button onClick={() => navigate(PAGAR_DE_NUEVO)}>Volver a intentar el pago</Button>
        </div>
      )}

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
          onReintentar={() => navigate(PAGAR_DE_NUEVO)}
          onConsultar={() => void confirmacion.refetch()}
          consultando={confirmacion.isFetching}
          onVerEstudios={() => navigate('/paciente/estudios')}
        />
      )}
    </PageContainer>
  )
}
