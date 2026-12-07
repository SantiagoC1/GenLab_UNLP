import { Icon } from './Icon'
import { TONE_CLASS, statusInfo, type StatusKind, type StatusTone } from './status'

/**
 * The state of a study, of an authorization or of a payment, as a chip with an icon and the text
 * of the state: the color is never the only signal.
 *
 *   <StatusBadge kind="estudio" status="TurnoSacado" />
 *   <StatusBadge kind="autorizacion" status="Pendiente" />
 *   <StatusBadge kind="pago" status="aprobado" />
 *
 * `tone` and `label` can be forced for a state the map does not know.
 */
export function StatusBadge({
  kind,
  status,
  label,
  tone,
}: {
  kind: StatusKind
  status: string
  label?: string
  tone?: StatusTone
}) {
  const info = statusInfo(kind, status)
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium whitespace-nowrap ${TONE_CLASS[tone ?? info.tone]}`}
    >
      <Icon name={info.icon} size={14} />
      {label ?? info.label}
    </span>
  )
}
