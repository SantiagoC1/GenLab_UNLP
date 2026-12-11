import { useQuery } from '@tanstack/react-query'
import { formatDateTime } from '../components/ui/format'
import { api } from './api'

/** Una modificación guardada en la auditoría, tal como la devuelve el backend. */
export interface AuditEntry {
  id: number
  entity: string
  entity_id: string
  action: string
  changed_at: string
  changed_by_name: string | null
  details: Record<string, unknown>
}

export const ENTITY_LABELS: Record<string, string> = {
  paciente: 'Paciente',
  familiares: 'Familiares',
  historia_clinica: 'Historia clínica',
  estudio: 'Estudio',
  lote: 'Lote',
}

export const ACTION_LABELS: Record<string, string> = {
  alta: 'Alta',
  modificacion: 'Modificación',
  autorizacion: 'Autorización',
  lectura: 'Lectura',
}

/** Las últimas modificaciones, de todas las entidades o solo de una. */
export function useAuditEntries(entity: string, entityId = '') {
  const params = new URLSearchParams()
  if (entity) params.set('entity', entity)
  if (entityId) params.set('entity_id', entityId)
  const query = params.size > 0 ? `?${params.toString()}` : ''
  return useQuery({
    queryKey: ['audit', entity, entityId],
    queryFn: () => api<AuditEntry[]>(`/auditoria${query}`),
  })
}

const STUDY_CHANGE_LABELS: Record<string, string> = {
  cobertura: 'Cobertura elegida',
  cupon_aplicado: 'Cupón aplicado',
  cupon_quitado: 'Cupón quitado',
  demanda: 'Demanda judicial enviada',
  autorizacion: 'Respuesta de la obra social',
  presupuesto: 'Presupuesto emitido',
  pago: 'Pago confirmado',
  remuestreo: 'Remuestreo solicitado',
}

const BATCH_CHANGE_LABELS: Record<string, string> = {
  entrega_de_muestras: 'Entrega de muestras: se asignaron estudios',
  autorizacion_ministerio: 'Autorizado por el Ministerio',
  retiro_programado: 'Retiro programado con FedEx',
  retirado_por_fedex: 'Retirado por FedEx, en viaje a Corea',
  study_detached_for_resampling: 'Estudio sacado del lote por un remuestreo',
}

/** What the change of a study adds to the line: only what the audit stores (no personal data). */
function studyChangeDetail(details: Record<string, unknown>): string[] {
  const text = (key: string, label: string, suffix = '') =>
    details[key] !== undefined && details[key] !== null ? [`${label} ${details[key]}${suffix}`] : []
  switch (details.cambio) {
    case 'cobertura':
      return text('obra_social', 'Obra social')
    case 'cupon_aplicado':
      return [...text('codigo', 'Código'), ...text('descuento', 'Descuento', '%')]
    case 'cupon_quitado':
      return text('codigo', 'Código')
    case 'autorizacion':
      return [...text('resultado', 'Resultado'), ...text('porcentaje', 'Cobertura', '%')]
    case 'presupuesto':
      return text('importe_usd', 'Importe USD')
    case 'pago':
      return [
        ...text('payment_id', 'Pago'),
        ...(details.importe !== undefined
          ? [`${details.importe} ${details.moneda ?? ''}`.trim()]
          : []),
      ]
    case 'remuestreo':
      return text('motivo', 'Motivo')
    default:
      return []
  }
}

/** A line with the simple values of the details, for an entity that has no wording of its own. */
function describeGeneric(details: Record<string, unknown>): string {
  const parts = Object.entries(details)
    .filter(([, value]) => ['string', 'number', 'boolean'].includes(typeof value))
    .map(([key, value]) => `${key.replaceAll('_', ' ')}: ${value}`)
  return parts.length > 0 ? parts.join(' · ') : '—'
}

/** Escribe en una línea lo que cambió, según el tipo de entidad. */
export function describeEntry(entry: AuditEntry): string {
  const details = entry.details
  if (entry.entity === 'paciente') {
    return `${details.nombre} · DNI ${details.dni}`
  }
  if (entry.entity === 'historia_clinica') {
    return `Paciente ${details.paciente} · Médico ${details.medico}`
  }
  if (entry.entity === 'estudio') {
    const change = String(details.cambio ?? '')
    return [
      `Estudio #${entry.entity_id}`,
      STUDY_CHANGE_LABELS[change] ?? (change || 'Modificación'),
      ...studyChangeDetail(details),
    ].join(' · ')
  }
  if (entry.entity === 'lote') {
    const change = String(details.cambio ?? details.operation ?? '')
    return [
      `Lote #${entry.entity_id}`,
      BATCH_CHANGE_LABELS[change] ?? (change || 'Modificación'),
      ...(typeof details.retiro === 'string' ? [`Retiro ${formatDateTime(details.retiro)}`] : []),
      ...(details.study_id !== undefined ? [`Estudio #${details.study_id}`] : []),
    ].join(' · ')
  }
  if (entry.entity !== 'familiares') return describeGeneric(details)
  const parts = [`Paciente ${details.paciente}`]
  const groups: [string, string][] = [
    ['agregados', 'Agregó'],
    ['quitados', 'Quitó'],
    ['modificados', 'Modificó'],
  ]
  for (const [key, verb] of groups) {
    const names = (details[key] as string[] | undefined) ?? []
    if (names.length > 0) parts.push(`${verb}: ${names.join(', ')}`)
  }
  return parts.join(' · ')
}
