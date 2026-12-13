import { useQuery } from '@tanstack/react-query'
import { api } from './api'

/** Un médico al que el paciente puede autorizar. */
export interface DoctorOption {
  id: string
  name: string
  license_number: string | null
}

/** Un paciente de la cuenta y los médicos que autorizó a ver su historia clínica. */
export interface PatientAccess {
  patient_id: string
  patient_name: string
  doctors: { id: string; name: string }[]
}

/** Un paciente cuya historia clínica puede ver el médico. */
export interface DoctorPatient {
  id: string
  name: string
  dni: string
}

/** La historia clínica de un paciente. */
export interface ClinicalRecord {
  patient_id: string
  patient_name: string
  dni: string
  birth_date: string
  clinical_summary: string
}

export const ACCESS_KEY = ['clinical-record', 'access']

/** Los pacientes de la cuenta con los médicos autorizados. */
export function usePatientAccess() {
  return useQuery({
    queryKey: ACCESS_KEY,
    queryFn: () => api<PatientAccess[]>('/historia_clinica/access'),
  })
}

/** Los médicos tratantes a los que se puede dar acceso. */
export function useDoctorOptions() {
  return useQuery({
    queryKey: ['clinical-record', 'doctors'],
    queryFn: () => api<DoctorOption[]>('/historia_clinica/doctors'),
  })
}

/** Los pacientes cuya historia clínica puede ver el médico. */
export function useDoctorPatients() {
  return useQuery({
    queryKey: ['clinical-record', 'patients'],
    queryFn: () => api<DoctorPatient[]>('/historia_clinica/patients'),
  })
}

/** La historia clínica de un paciente; no pide nada hasta que se elige uno. */
export function useClinicalRecord(patientId: string) {
  return useQuery({
    queryKey: ['clinical-record', 'record', patientId],
    queryFn: () => api<ClinicalRecord>(`/historia_clinica/patients/${patientId}`),
    enabled: patientId !== '',
  })
}
