import { useNavigate } from 'react-router-dom'
import { Alert } from '../../components/Alert'
import { Badge } from '../../components/Badge'
import { Button } from '../../components/Button'
import { ComprobanteButton } from '../../components/ComprobanteButton'
import { describirMetodo, describirRechazo, type ConfirmacionDePago } from '../../lib/mercadopago'
import { ResumenDelPago } from './DetalleDelCobro'

interface Props {
  pago: ConfirmacionDePago
  /** Rejected: try to pay again. */
  onReintentar: () => void
  /** Pending or not found yet: ask Mercado Pago again. */
  onConsultar: () => void
  consultando?: boolean
  /** Rejected: the checkout is being created. */
  reintentando?: boolean
  onVerEstudios: () => void
}

/**
 * What happened with a payment: approved (with the installments plan), pending, rejected, or not
 * found yet. The same view is shown when the patient comes back from Mercado Pago and when they
 * ask "Ya pagué".
 */
export function ResultadoDelPago({
  pago,
  onReintentar,
  onConsultar,
  consultando,
  reintentando,
  onVerEstudios,
}: Props) {
  if (pago.resultado === 'aprobado') return <Aprobado pago={pago} />

  if (pago.resultado === 'pendiente') {
    return (
      <div className="space-y-3">
        <Alert kind="info">
          Tu pago está pendiente de acreditación. Cuando Mercado Pago lo apruebe lo vamos a
          registrar y tu estudio va a pasar a Pagado. Todavía no se registró ningún pago.
        </Alert>
        <div className="flex flex-wrap gap-3">
          <Button variant="secondary" onClick={onConsultar} loading={consultando}>
            Volver a consultar
          </Button>
          <Button variant="secondary" onClick={onVerEstudios}>
            Ir a mis estudios
          </Button>
        </div>
      </div>
    )
  }

  if (pago.resultado === 'sin_pago') {
    return (
      <div className="space-y-3">
        <Alert kind="info">
          Todavía no encontramos tu pago. Si recién pagaste, Mercado Pago puede tardar unos minutos
          en mostrarlo. No se registró ningún pago ni se cambió tu estudio.
        </Alert>
        <Button variant="secondary" onClick={onConsultar} loading={consultando}>
          Volver a consultar
        </Button>
      </div>
    )
  }

  return (
    <div className="space-y-3">
      <Alert kind="error">
        El pago no se realizó. {describirRechazo(pago.detalle_mp)} No se registró ningún pago y tu
        estudio sigue sin pagar.
      </Alert>
      <Button onClick={onReintentar} loading={reintentando}>
        Reintentar el pago
      </Button>
    </div>
  )
}

function Aprobado({ pago }: { pago: ConfirmacionDePago }) {
  const navigate = useNavigate()
  return (
    <div className="space-y-4">
      <Alert kind="success">
        Pago aprobado. Tu estudio {pago.estudio_id} está {pago.estado_estudio} y ya podés sacar tu
        turno de extracción.
      </Alert>

      <section
        aria-labelledby="plan-de-pago"
        className="space-y-3 rounded-card border border-hair bg-panel p-4 text-sm text-ink sm:p-6"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 id="plan-de-pago" className="font-medium">
            Tu plan de pago
          </h2>
          <Badge tone="ok">Aprobado</Badge>
        </div>
        <ResumenDelPago
          usd={pago.importe_usd}
          cupon={pago.cupon}
          ars={pago.importe_ars}
          cuotas={pago.cuotas}
          valorCuota={pago.valor_cuota}
          totalPagadoArs={pago.total_pagado_ars}
        />
        <dl className="space-y-2">
          <div>
            <dt className="text-muted">Medio de pago</dt>
            <dd>{describirMetodo(pago.metodo)}</dd>
          </div>
          {pago.mp_payment_id && (
            <div>
              <dt className="text-muted">Número de pago de Mercado Pago</dt>
              <dd className="tabular">{pago.mp_payment_id}</dd>
            </div>
          )}
        </dl>
        <p className="text-muted">Las cuotas las maneja Mercado Pago.</p>
      </section>
      <ComprobanteButton estudioId={pago.estudio_id} />

      <Button onClick={() => navigate('/paciente/turno')}>Sacar turno de extracción</Button>
    </div>
  )
}
