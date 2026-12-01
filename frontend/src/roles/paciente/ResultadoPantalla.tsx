import { useEffect, useState } from 'react'
import { api, ApiError } from '../../lib/api'
import { useSearchParams } from 'react-router-dom'
import { useMockActor } from '../../lib/mockIdentity'
import { FIELD_CLASS } from '../../components/TextField'
import { Alert } from '../../components/Alert'
import { Button } from '../../components/Button'
import { LoadingRows } from '../../components/Skeleton'
import { PageHeader } from '../../components/PageHeader'

type ResultSummary = {
  study_id: number
  state: string
  variant_count: number
  negative: boolean
  completed_at: string
}

const PATIENTS = [
  { id: 'patient-1', name: 'Paciente de prueba 1' },
  { id: 'patient-2', name: 'Paciente de prueba 2' },
]

const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

export default function ResultadoPantalla() {
  const [patientId, setPatientId] = useMockActor('paciente')
  const [searchParams] = useSearchParams()
  const requestedStudyId = Number(searchParams.get('study_id'))
  const [results, setResults] = useState<ResultSummary[]>([])
  // The first load starts with the screen.
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  // Another patient: the load below starts, and the results shown stay until it ends.
  const [shownPatientId, setShownPatientId] = useState(patientId)
  if (patientId !== shownPatientId) {
    setShownPatientId(patientId)
    setLoading(true)
    setError('')
  }

  useEffect(() => {
    let cancelled = false

    api<ResultSummary[]>(
      `/bioinformatics/results?role=paciente&actor_id=${encodeURIComponent(patientId)}`,
    )
      .then((data) => {
        if (!cancelled) setResults(data)
      })
      .catch((caught) => {
        if (!cancelled) {
          setError(
            caught instanceof ApiError ? caught.message : 'No se pudieron cargar los resultados.',
          )
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })

    return () => {
      cancelled = true
    }
  }, [patientId])

  async function downloadPdf(studyId: number) {
    setError('')

    try {
      const response = await fetch(
        `${API_URL}/bioinformatics/results/${studyId}/pdf?role=paciente&actor_id=${encodeURIComponent(patientId)}`,
      )

      if (!response.ok) {
        throw new Error('No se pudo descargar el PDF.')
      }

      const blob = await response.blob()
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = `resultado-estudio-${studyId}.pdf`
      document.body.appendChild(link)
      link.click()
      link.remove()
      URL.revokeObjectURL(url)
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'No se pudo descargar el PDF.')
    }
  }

  return (
    <section className="space-y-6">
      <PageHeader
        title="Descargar el resultado del estudio"
        description="Descargá los resultados disponibles desde la plataforma."
      />

      <div className="max-w-md rounded-card border border-hair bg-panel shadow-card p-4">
        <label htmlFor="result-patient" className="block text-sm font-medium">
          Paciente de prueba
        </label>
        <select
          id="result-patient"
          value={patientId}
          onChange={(event) => setPatientId(event.target.value)}
          className={FIELD_CLASS}
        >
          {PATIENTS.map((patient) => (
            <option key={patient.id} value={patient.id}>
              {patient.name}
            </option>
          ))}
        </select>
      </div>

      {error && <Alert kind="error">{error}</Alert>}

      <div className="rounded-card border border-hair bg-panel shadow-card p-5">
        <h2 className="mb-4 text-lg font-semibold">Mis resultados disponibles</h2>

        {loading && <LoadingRows rows={3} label="Cargando..." />}

        {!loading && results.length === 0 && (
          <p className="text-sm text-muted">Todavía no hay resultados disponibles.</p>
        )}

        <div className="space-y-3">
          {results.map((result) => (
            <div
              key={result.study_id}
              className={`flex flex-wrap items-center justify-between gap-3 rounded-control bg-panel-2 p-4 ${
                result.study_id === requestedStudyId ? 'border-brand bg-brand-soft' : ''
              }`}
            >
              <div>
                <p className="font-medium">Estudio #{result.study_id}</p>
                <p className="text-sm text-muted">Resultado disponible</p>
              </div>

              <Button disabled={loading} onClick={() => void downloadPdf(result.study_id)}>
                Descargar PDF
              </Button>
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}
