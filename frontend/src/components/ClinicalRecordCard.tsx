import { ErrorState } from './ErrorState'
import { LoadingBlock } from './Skeleton'
import { errorMessage } from '../lib/api'
import { useClinicalRecord } from '../lib/clinicalRecord'

/**
 * La historia clínica de un paciente (datos básicos y resumen). La usan el
 * médico y el paciente; no pide nada mientras `patientId` esté vacío.
 */
export function ClinicalRecordCard({ patientId }: { patientId: string }) {
  const record = useClinicalRecord(patientId)

  if (record.isFetching) return <LoadingBlock />
  if (record.isError) {
    return (
      <ErrorState onRetry={() => void record.refetch()}>{errorMessage(record.error)}</ErrorState>
    )
  }
  if (!record.data) return null

  return (
    <article className="mt-4 max-w-xl" aria-label="Historia clínica del paciente">
      <h3 className="text-lg font-semibold text-ink">{record.data.patient_name}</h3>
      <p className="mt-1 text-sm text-muted">
        DNI {record.data.dni} · Nacimiento {record.data.birth_date}
      </p>
      <h4 className="mt-4 text-sm font-medium text-ink">Resumen de historia clínica</h4>
      <p className="mt-1 whitespace-pre-line text-sm text-ink-soft">
        {record.data.clinical_summary}
      </p>
    </article>
  )
}
