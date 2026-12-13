import type { IconName } from './Icon'

/**
 * The one place that says how each state looks: icon + label + tone. Nothing else in the app
 * should map a state to a color. The three families are the ones of the platform: the study
 * (the 12 states of its life cycle), the answer of the obra social, the result of a payment and
 * the state of an extraction appointment, of a batch, of a FedEx pickup, of the carrier's route
 * and of a coupon.
 */
export type StatusTone = 'neutral' | 'info' | 'success' | 'warning' | 'danger'
export type StatusKind =
  | 'estudio'
  | 'autorizacion'
  | 'pago'
  | 'turno'
  | 'lote'
  | 'envio'
  | 'recorrido'
  | 'cupon'
  | 'usuario'
  | 'comprobante'

export interface StatusInfo {
  label: string
  tone: StatusTone
  icon: IconName
}

/** The 12 states of a study, by the value the backend sends. The labels are the LEL vocabulary. */
export const STUDY_STATUS = {
  Creado: { label: 'Creado', tone: 'neutral', icon: 'circle' },
  Pagado: { label: 'Pagado', tone: 'success', icon: 'check' },
  Autorizado: { label: 'Autorizado', tone: 'success', icon: 'check' },
  Rechazado: { label: 'Rechazado', tone: 'danger', icon: 'x' },
  TurnoSacado: { label: 'Turno sacado', tone: 'info', icon: 'calendar' },
  ListoParaRetirar: { label: 'Listo para retirar', tone: 'info', icon: 'box' },
  EnCaminoAlLaboratorioCentral: {
    label: 'En camino al laboratorio central',
    tone: 'info',
    icon: 'truck',
  },
  EnLaboratorioCentral: { label: 'En el laboratorio central', tone: 'info', icon: 'flask' },
  EnViajeACorea: { label: 'En viaje a Corea', tone: 'info', icon: 'send' },
  EnElAreaDeBioinformatica: {
    label: 'En el área de bioinformática',
    tone: 'info',
    icon: 'inbox',
  },
  EnAnalisisPorUnBioinformatico: { label: 'En análisis', tone: 'warning', icon: 'clock' },
  ResultadoDisponible: { label: 'Resultado disponible', tone: 'success', icon: 'file' },
} as const satisfies Record<string, StatusInfo>

export type StudyState = keyof typeof STUDY_STATUS

/** The answer of the obra social: the state we keep, and the one its module reports. */
export const AUTHORIZATION_STATUS = {
  Pendiente: { label: 'Pendiente', tone: 'warning', icon: 'clock' },
  Autorizado: { label: 'Autorizado', tone: 'success', icon: 'check' },
  Rechazado: { label: 'Rechazado', tone: 'danger', icon: 'x' },
  pendiente: { label: 'Pendiente', tone: 'warning', icon: 'clock' },
  autorizada: { label: 'Autorizada', tone: 'success', icon: 'check' },
  rechazada: { label: 'Rechazada', tone: 'danger', icon: 'x' },
  demanda_en_curso: { label: 'Demanda en curso', tone: 'info', icon: 'file' },
} as const satisfies Record<string, StatusInfo>

/** The result of a payment through Mercado Pago, as the platform reports it. */
export const PAYMENT_STATUS = {
  aprobado: { label: 'Pago aprobado', tone: 'success', icon: 'check' },
  pendiente: { label: 'Pago pendiente', tone: 'warning', icon: 'clock' },
  rechazado: { label: 'Pago rechazado', tone: 'danger', icon: 'x' },
  sin_pago: { label: 'Sin pago', tone: 'neutral', icon: 'circle' },
} as const satisfies Record<string, StatusInfo>

/** The state of an extraction appointment, by the value the backend sends. */
export const TURN_STATUS = {
  Programado: { label: 'Programado', tone: 'info', icon: 'calendar' },
  Cancelado: { label: 'Cancelado', tone: 'neutral', icon: 'x' },
  Ausente: { label: 'Ausente', tone: 'warning', icon: 'warning' },
} as const satisfies Record<string, StatusInfo>

/** The state of a batch of samples (the lab's own), plus "En evaluación" while the ministry answers. */
export const BATCH_STATUS = {
  Abierto: { label: 'Abierto', tone: 'neutral', icon: 'circle' },
  Cerrado: { label: 'Cerrado', tone: 'warning', icon: 'clock' },
  Autorizado: { label: 'Autorizado', tone: 'success', icon: 'check' },
  RetiroProgramado: { label: 'Retiro programado', tone: 'success', icon: 'calendar' },
  EnViajeACorea: { label: 'En viaje a Corea', tone: 'success', icon: 'send' },
  EnEvaluacion: { label: 'En evaluación', tone: 'warning', icon: 'clock' },
} as const satisfies Record<string, StatusInfo>

/** The FedEx pickup of a batch. */
export const SHIPMENT_STATUS = {
  Programado: { label: 'Programado', tone: 'info', icon: 'calendar' },
  Retirado: { label: 'Retirado', tone: 'success', icon: 'check' },
} as const satisfies Record<string, StatusInfo>

/** The stops of the carrier's route and the delivery of the whole route. */
export const ROUTE_STATUS = {
  Completado: { label: 'Completado', tone: 'success', icon: 'check' },
  SinRecolectar: { label: 'Sin recolectar', tone: 'warning', icon: 'clock' },
  Entregado: { label: 'Entregado', tone: 'success', icon: 'truck' },
} as const satisfies Record<string, StatusInfo>

/** The state of a discount coupon, as the coupons module reports it. */
export const COUPON_STATUS = {
  Vigente: { label: 'Vigente', tone: 'success', icon: 'check' },
  Usado: { label: 'Usado', tone: 'neutral', icon: 'check' },
} as const satisfies Record<string, StatusInfo>

/** The state of a user account, worked out by the screen from `blocked` and `approved`. */
export const USER_STATUS = {
  Activo: { label: 'Activo', tone: 'success', icon: 'check' },
  Bloqueado: { label: 'Bloqueado', tone: 'danger', icon: 'x' },
  Pendiente: { label: 'Pendiente de aprobación', tone: 'warning', icon: 'clock' },
} as const satisfies Record<string, StatusInfo>

/** The invoice voucher of a payment (simulated ARCA): the state the backend sends. */
export const VOUCHER_STATUS = {
  Emitida: { label: 'Comprobante disponible', tone: 'success', icon: 'file' },
  Pendiente: { label: 'Comprobante en preparación', tone: 'warning', icon: 'clock' },
} as const satisfies Record<string, StatusInfo>

const FAMILIES: Record<StatusKind, Record<string, StatusInfo>> = {
  estudio: STUDY_STATUS,
  autorizacion: AUTHORIZATION_STATUS,
  pago: PAYMENT_STATUS,
  turno: TURN_STATUS,
  lote: BATCH_STATUS,
  envio: SHIPMENT_STATUS,
  recorrido: ROUTE_STATUS,
  cupon: COUPON_STATUS,
  usuario: USER_STATUS,
  comprobante: VOUCHER_STATUS,
}

/**
 * How a state looks. A value the map does not know still gets a neutral badge with its own text,
 * so a new state of the backend never renders as an empty chip.
 */
export function statusInfo(kind: StatusKind, status: string): StatusInfo {
  return FAMILIES[kind][status] ?? { label: status, tone: 'neutral', icon: 'circle' }
}

/** The classes of each tone: a soft background and the text color of the same status. */
export const TONE_CLASS: Record<StatusTone, string> = {
  neutral: 'bg-panel-2 text-ink-soft',
  info: 'bg-info-soft text-info',
  success: 'bg-ok-soft text-ok',
  warning: 'bg-warn-soft text-warn',
  danger: 'bg-error-soft text-error',
}
