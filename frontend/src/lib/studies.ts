import { useMutation, useQuery } from '@tanstack/react-query'
import { api, json } from './api'
import { useDebouncedValue } from './useDebouncedValue'

export type GeneOrigin = 'patologia' | 'hallazgo_secundario' | 'manual'

export interface StudyGene {
  gene: string
  origin: GeneOrigin
}

/** El estudio recién creado, tal como lo devuelve el backend. */
export interface CreatedStudy {
  id: number
  state: string
  pompe_urgent: boolean
  secondary_findings: boolean
  genes: StudyGene[]
}

export interface StudyRequest {
  patient_id: string
  pathology_ids: number[]
  secondary_findings: boolean
  manual_genes: string[]
}

export const ORIGIN_LABELS: Record<GeneOrigin, string> = {
  patologia: 'De la patología',
  hallazgo_secundario: 'Hallazgo secundario',
  manual: 'Agregado por el médico',
}

/** Deja el gen como lo guarda el backend: sin espacios y en mayúsculas. */
export function normalizeGene(text: string): string {
  return text.trim().toUpperCase()
}

/** Pide los genes de las patologías elegidas. No reintenta, para que un 503 se vea enseguida. */
export function useStudyGenes(pathologyIds: number[], secondaryFindings: boolean) {
  const params = new URLSearchParams({
    pathology_ids: pathologyIds.join(','),
    secondary_findings: String(secondaryFindings),
  })
  return useQuery({
    queryKey: ['study-genes', pathologyIds, secondaryFindings],
    queryFn: () => api<{ genes: StudyGene[] }>(`/consulta_medica/studies/genes?${params}`),
    enabled: pathologyIds.length > 0,
    retry: false,
  })
}

/** Sugiere genes de Apigen que empiezan con lo que escribe el médico, para agregar uno a mano. */
export function useGeneSuggestions(text: string) {
  const prefix = useDebouncedValue(normalizeGene(text))
  const query = useQuery({
    queryKey: ['gene-search', prefix],
    queryFn: () =>
      api<{ genes: string[] }>(
        `/consulta_medica/studies/gene-search?${new URLSearchParams({ q: prefix })}`,
      ),
    enabled: /^[A-Z0-9-]{1,20}$/.test(prefix),
    retry: false,
  })
  return query.data?.genes ?? []
}

/** Hook de TanStack Query que solicita el estudio. */
export function useCreateStudy() {
  return useMutation({
    mutationFn: (request: StudyRequest) =>
      api<CreatedStudy>('/consulta_medica/studies', { method: 'POST', ...json(request) }),
  })
}

/** Una fila de "Mis estudios", tal como la devuelve el backend. */
export interface StudyListItem {
  id: number
  state: string
  pompe_urgent: boolean
  created_at: string
  state_changed_at: string
  patient_name: string
  patient_dni: string
  pathologies: string[]
  gene_count: number
}

export const STATE_LABELS: Record<string, string> = {
  Creado: 'Creado',
  Pagado: 'Pagado',
  Autorizado: 'Autorizado',
  Rechazado: 'Rechazado',
  TurnoSacado: 'Turno sacado',
  ListoParaRetirar: 'Listo para retirar',
  EnCaminoAlLaboratorioCentral: 'En camino al laboratorio central',
  EnLaboratorioCentral: 'En el laboratorio central',
  EnViajeACorea: 'En viaje a Corea',
  EnElAreaDeBioinformatica: 'En el área de bioinformática',
  EnAnalisisPorUnBioinformatico: 'En análisis',
  ResultadoDisponible: 'Resultado disponible',
}

/** Los estudios que pidió el médico tratante que inició sesión. */
export function useDoctorStudies() {
  return useQuery({
    queryKey: ['studies', 'doctor'],
    queryFn: () => api<StudyListItem[]>('/consulta_medica/studies'),
  })
}

/** Los estudios del paciente que inició sesión (y los de sus hijos, si es padre o madre). */
export function usePatientStudies() {
  return useQuery({
    queryKey: ['studies', 'patient'],
    queryFn: () => api<StudyListItem[]>('/consulta_medica/my-studies'),
  })
}

/** Un cambio de estado del estudio, tal como lo devuelve el backend. */
export interface StateChange {
  id: number
  from_state: string | null
  to_state: string
  changed_at: string
  changed_by_name: string | null
  seconds_since_previous: number | null
}

/** Pide el historial de estados del estudio solo cuando la pantalla lo abre. */
export function useStudyHistory(studyId: number, enabled: boolean) {
  return useQuery({
    queryKey: ['studies', 'history', studyId],
    queryFn: () => api<StateChange[]>(`/consulta_medica/studies/${studyId}/history`),
    enabled,
  })
}

/** Escribe una duración en segundos como "2 d 3 h", "45 min" o "menos de 1 min". */
export function formatDuration(seconds: number): string {
  const days = Math.floor(seconds / 86400)
  const hours = Math.floor((seconds % 86400) / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  if (days > 0) return hours > 0 ? `${days} d ${hours} h` : `${days} d`
  if (hours > 0) return minutes > 0 ? `${hours} h ${minutes} min` : `${hours} h`
  return minutes > 0 ? `${minutes} min` : 'menos de 1 min'
}
