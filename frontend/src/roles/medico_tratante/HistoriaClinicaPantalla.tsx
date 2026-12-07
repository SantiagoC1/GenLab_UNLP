import { useState } from 'react'
import { ClinicalRecordCard } from '../../components/ClinicalRecordCard'
import { EmptyState } from '../../components/EmptyState'
import { ErrorState } from '../../components/ErrorState'
import { PageContainer } from '../../components/PageContainer'
import { PageHeader } from '../../components/PageHeader'
import { SelectField } from '../../components/SelectField'
import { LoadingBlock } from '../../components/Skeleton'
import { useDoctorPatients } from '../../lib/clinicalRecord'

/**
 * La historia clínica de los pacientes que el médico dio de alta o que lo
 * autorizaron. Cada vez que se abre una, queda en la auditoría.
 */
export default function HistoriaClinicaPantalla() {
  const patients = useDoctorPatients()
  const [patientId, setPatientId] = useState('')

  return (
    <PageContainer>
      <PageHeader
        title="Historia clínica"
        description="Pacientes que diste de alta o que te autorizaron."
      />
      {patients.isPending && <LoadingBlock />}
      {patients.isError && (
        <ErrorState onRetry={() => void patients.refetch()}>{patients.error.message}</ErrorState>
      )}
      {patients.data?.length === 0 && (
        <EmptyState>Todavía no tenés pacientes con historia clínica para ver.</EmptyState>
      )}
      {patients.data && patients.data.length > 0 && (
        <div className="max-w-xl">
          <SelectField
            label="Paciente"
            value={patientId}
            onChange={(e) => setPatientId(e.target.value)}
          >
            <option value="">Elegí un paciente</option>
            {patients.data.map((patient) => (
              <option key={patient.id} value={patient.id}>
                {patient.name} · DNI {patient.dni}
              </option>
            ))}
          </SelectField>
        </div>
      )}
      {patientId !== '' && <ClinicalRecordCard patientId={patientId} />}
    </PageContainer>
  )
}
