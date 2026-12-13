import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Alert } from '../../components/Alert'
import { Button } from '../../components/Button'
import { ClinicalRecordCard } from '../../components/ClinicalRecordCard'
import { EmptyState } from '../../components/EmptyState'
import { ErrorState } from '../../components/ErrorState'
import { ConfirmDialog } from '../../components/ui/ConfirmDialog'
import { PageContainer } from '../../components/PageContainer'
import { PageHeader } from '../../components/PageHeader'
import { SelectField } from '../../components/SelectField'
import { LoadingBlock } from '../../components/Skeleton'
import { api, errorMessage, json } from '../../lib/api'
import {
  ACCESS_KEY,
  useDoctorOptions,
  usePatientAccess,
  type PatientAccess,
} from '../../lib/clinicalRecord'

/**
 * La historia clínica del paciente y los médicos que pueden verla. Además
 * de su médico tratante, el paciente (o su padre o madre) puede autorizar a
 * otros médicos; la autorización no se puede quitar.
 */
export default function HistoriaClinicaPantalla() {
  const access = usePatientAccess()

  return (
    <PageContainer>
      <PageHeader
        title="Historia clínica"
        description="Mirá tu historia clínica y elegí qué médicos pueden verla."
      />
      {access.isPending && <LoadingBlock />}
      {access.isError && (
        <ErrorState onRetry={() => void access.refetch()}>{access.error.message}</ErrorState>
      )}
      {access.data?.length === 0 && <EmptyState>No hay pacientes en tu cuenta.</EmptyState>}
      {access.data?.map((patient) => (
        <PatientAccessCard key={patient.patient_id} patient={patient} />
      ))}
    </PageContainer>
  )
}

/** Un paciente con su historia clínica, sus médicos autorizados y el formulario para sumar otro. */
function PatientAccessCard({ patient }: { patient: PatientAccess }) {
  const queryClient = useQueryClient()
  const doctors = useDoctorOptions()
  const [doctorId, setDoctorId] = useState('')
  const [confirming, setConfirming] = useState(false)
  const [showRecord, setShowRecord] = useState(false)

  const authorize = useMutation({
    mutationFn: (id: string) =>
      api<PatientAccess[]>('/historia_clinica/access', {
        method: 'POST',
        ...json({ patient_id: patient.patient_id, doctor_id: id }),
      }),
    onSuccess: (list) => {
      queryClient.setQueryData(ACCESS_KEY, list)
      setDoctorId('')
    },
    onSettled: () => setConfirming(false),
  })

  const authorizedIds = patient.doctors.map((doctor) => doctor.id)
  const options = (doctors.data ?? []).filter((doctor) => !authorizedIds.includes(doctor.id))
  const chosen = options.find((doctor) => doctor.id === doctorId)

  return (
    <section className="mb-8 max-w-xl" aria-labelledby={`paciente-${patient.patient_id}`}>
      <h2 id={`paciente-${patient.patient_id}`} className="text-lg font-semibold text-ink">
        {patient.patient_name}
      </h2>
      <div className="mt-2">
        <Button variant="secondary" onClick={() => setShowRecord((shown) => !shown)}>
          {showRecord ? 'Ocultar historia clínica' : 'Ver historia clínica'}
        </Button>
      </div>
      {showRecord && <ClinicalRecordCard patientId={patient.patient_id} />}

      <h3 className="mt-6 text-sm font-medium text-ink">Médicos autorizados</h3>
      <p className="mt-1 text-sm text-muted">
        Tu médico tratante siempre puede verla. Podés autorizar a otros médicos, pero después no se
        puede quitar la autorización.
      </p>
      {patient.doctors.length === 0 ? (
        <p className="mt-2 text-sm text-muted">Todavía no autorizaste a ningún otro médico.</p>
      ) : (
        <ul className="mt-2 divide-y divide-hair rounded-lg border border-hair">
          {patient.doctors.map((doctor) => (
            <li key={doctor.id} className="p-3 text-sm">
              {doctor.name}
            </li>
          ))}
        </ul>
      )}

      <form
        className="mt-4 flex items-end gap-3"
        onSubmit={(event) => {
          event.preventDefault()
          setConfirming(true)
        }}
      >
        <div className="flex-1">
          <SelectField
            label="Autorizar a un médico"
            value={doctorId}
            onChange={(e) => setDoctorId(e.target.value)}
          >
            <option value="">Elegí un médico</option>
            {options.map((doctor) => (
              <option key={doctor.id} value={doctor.id}>
                {doctor.name}
                {doctor.license_number ? ` · matrícula ${doctor.license_number}` : ''}
              </option>
            ))}
          </SelectField>
        </div>
        <Button type="submit" disabled={doctorId === ''}>
          Autorizar
        </Button>
      </form>
      {authorize.isError && (
        <Alert kind="error" className="mt-3">
          {errorMessage(authorize.error)}
        </Alert>
      )}

      <ConfirmDialog
        open={confirming}
        title="Confirmar la autorización"
        confirmLabel="Autorizar al médico"
        variant="destructive"
        loading={authorize.isPending}
        onConfirm={() => authorize.mutate(doctorId)}
        onCancel={() => setConfirming(false)}
      >
        {chosen?.name} va a poder ver la historia clínica de {patient.patient_name}. Esta
        autorización no se puede quitar después.
      </ConfirmDialog>
    </section>
  )
}
