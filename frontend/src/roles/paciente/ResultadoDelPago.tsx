import { Link } from 'react-router-dom'
import { Alert } from '../../components/Alert'
import { Badge } from '../../components/Badge'
import { Button } from '../../components/Button'
import {
  describirMetodo,
  describirRechazo,
  formatearMonto,
  type ConfirmacionDePago,
} from '../../lib/mercadopago'

interface Props {
  pago: ConfirmacionDePago
  /** Rejected: try to pay again. */
  onReintentar: () => void
  /** Pending or not found yet: ask Mercado Pago again. */
  onConsultar: () => void
  consultando?: boolean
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
      <Button onClick={onReintentar}>Reintentar el pago</Button>
    </div>
  )
}

function Aprobado({ pago }: { pago: ConfirmacionDePago }) {
  const cuotas = pago.cuotas ?? 1
  return (
    <div className="space-y-4">
      <Alert kind="success">
        Pago aprobado. Tu estudio {pago.estudio_id} está {pago.estado_estudio} y ya podés{' '}
        <Link to="/paciente/turno" className="font-medium underline">
          sacar tu turno de extracción
        </Link>
        .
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
        <dl className="space-y-2">
          <div>
            <dt className="text-muted">Importe del estudio</dt>
            <dd>
              USD {pago.importe_usd}
              {pago.cupon && ` (con el cupón ${pago.cupon})`}
            </dd>
          </div>
          <div>
            <dt className="text-muted">Medio de pago</dt>
            <dd>{describirMetodo(pago.metodo)}</dd>
          </div>
          <div className="rounded-control bg-brand-soft p-3">
            <dt className="text-muted">Cuotas</dt>
            <dd className="font-medium">
              {cuotas === 1
                ? 'Pago en una sola cuota'
                : `${cuotas} cuotas${
                    pago.valor_cuota !== null && pago.moneda
                      ? ` de ${formatearMonto(pago.valor_cuota, pago.moneda)}`
                      : ''
                  }`}
            </dd>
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
    </div>
  )
}
