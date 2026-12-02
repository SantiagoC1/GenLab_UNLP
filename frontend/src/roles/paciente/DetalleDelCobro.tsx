import { formatearArs, formatearUsd } from '../../lib/montos'

// REUTILIZABLE: how the patient sees what they pay, before paying and once paid. The budget is in
// USD but what is charged is in ARS, so the screens show both.

interface ImporteProps {
  /** The budget, before the coupon. */
  originalUsd: number
  originalArs?: number | null
  /** What is charged (with the coupon, if any). */
  usd: number
  ars?: number | null
  cupon?: { codigo: string; descuento?: number } | null
  /** What the line with the ARS amount says. */
  etiquetaArs?: string
}

/** Before paying: the price in USD and its equivalent in ARS, and the coupon discount if any. */
export function ImporteAPagar({
  originalUsd,
  originalArs,
  usd,
  ars,
  cupon,
  etiquetaArs = 'Equivalente en pesos',
}: ImporteProps) {
  return (
    <div className="space-y-1">
      {cupon && (
        <>
          <p>
            Importe del presupuesto: <s>{formatearUsd(originalUsd)}</s>
            {originalArs != null && (
              <>
                {' '}
                (<s>{formatearArs(originalArs)}</s>)
              </>
            )}
          </p>
          <p>
            Cupón {cupon.codigo}
            {cupon.descuento !== undefined && `: ${cupon.descuento}% de descuento`}
          </p>
        </>
      )}
      <p>
        Importe a abonar: <strong className="text-lg">{formatearUsd(usd)}</strong>
      </p>
      {ars != null && (
        <p>
          {etiquetaArs}: <strong>{formatearArs(ars)}</strong>
        </p>
      )}
      <p className="text-muted">Incluye la extracción y el turno.</p>
    </div>
  )
}

/** The cost of the installments is set by Mercado Pago, not by the platform. */
export function NotaDeFinanciacion() {
  return (
    <p className="text-muted">
      Si pagás en cuotas, Mercado Pago puede sumar un costo de financiación: el total que pagues
      puede ser mayor al importe del estudio.
    </p>
  )
}

interface PlanProps {
  usd: number | null
  cupon: string | null
  ars?: number | null
  cuotas: number | null
  valorCuota: number | null
  totalPagadoArs?: number | null
}

/** Once paid: the amount in ARS, the installments and the total the patient paid. */
export function ResumenDelPago({ usd, cupon, ars, cuotas, valorCuota, totalPagadoArs }: PlanProps) {
  const enCuotas = (cuotas ?? 1) > 1
  return (
    <dl className="space-y-2">
      {usd !== null && (
        <div>
          <dt className="text-muted">Importe del estudio</dt>
          <dd>
            {formatearUsd(usd)}
            {cupon && ` (con el cupón ${cupon})`}
          </dd>
        </div>
      )}
      {ars != null && (
        <div>
          <dt className="text-muted">Importe abonado</dt>
          <dd>{formatearArs(ars)}</dd>
        </div>
      )}
      <div className="rounded-control bg-brand-soft p-3">
        <dt className="text-muted">Cuotas</dt>
        <dd className="font-medium">
          {enCuotas
            ? `${cuotas} cuotas${valorCuota != null ? ` de ${formatearArs(valorCuota)}` : ''}`
            : 'Pago en una sola cuota'}
        </dd>
      </div>
      {totalPagadoArs != null && (
        <div>
          <dt className="text-muted">Total pagado</dt>
          <dd className="font-medium">
            {formatearArs(totalPagadoArs)}
            {enCuotas && ars != null && totalPagadoArs > ars && (
              <span className="font-normal text-muted"> (incluye la financiación)</span>
            )}
          </dd>
        </div>
      )}
    </dl>
  )
}
