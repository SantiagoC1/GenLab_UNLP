import { useQuery } from '@tanstack/react-query'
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
}

export const ACTION_LABELS: Record<string, string> = {
  alta: 'Alta',
  modificacion: 'Modificación',
  autorizacion: 'Autorización',
  lectura: 'Lectura',
}

/** Las últimas modificaciones, de todas las entidades o solo de una. */
export function useAuditEntries(entity: string) {
  const query = entity ? `?entity=${encodeURIComponent(entity)}` : ''
  return useQuery({
    queryKey: ['audit', entity],
    queryFn: () => api<AuditEntry[]>(`/auditoria${query}`),
  })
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
