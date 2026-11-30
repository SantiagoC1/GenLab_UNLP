import { useEffect, useState } from 'react'
import { api, ApiError, json } from '../../lib/api'
import { useSearchParams } from 'react-router-dom'
import { useMockActor } from '../../lib/mockIdentity'
import { FIELD_CLASS } from '../../components/TextField'
import { TD_CLASS, TH_CLASS } from '../../components/Table'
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

type Variant = {
  gene: string
  variant: string
  classification: string
}

type ResultDetail = ResultSummary & {
  pdf_available: boolean
  variants: Variant[] | null
}

type Pathology = {
  name: string
  simulated: boolean
}

type ReanalysisPreview = {
  study_id: number
  pathology: string
  candidate_genes: string[]
  analyzed_genes: string[]
  pending_genes: string[]
  excluded_genes: string[]
  can_request: boolean
  has_pending_request: boolean
  simulated: boolean
}

type ReanalysisRequest = {
  id: number
  study_id: number
  doctor_id: string
  pathology: string
  candidate_genes: string[]
  excluded_genes: string[]
  pending_genes: string[]
  requested_at: string
  status: string
  original_completed_at: string
  uses_existing_raw_data: boolean
  payment_required: boolean | null
  simulated: boolean
}

const DOCTORS = [
  { id: 'doctor-1', name: 'Médico tratante de prueba 1' },
  { id: 'doctor-2', name: 'Médico tratante de prueba 2' },
]

const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : 'No se pudo completar la operación.'
}

function query(params: Record<string, string>): string {
  return new URLSearchParams(params).toString()
}

/** The detail of a result and the reanalysis request of the doctor for that study. */
function fetchResultAndRequest(studyId: number, doctorId: string) {
  return Promise.all([
    api<ResultDetail>(
      `/bioinformatics/results/${studyId}?${query({
        role: 'medico_tratante',
        actor_id: doctorId,
      })}`,
    ),
    api<ReanalysisRequest | null>(
      `/bioinformatics/studies/${studyId}/reanalysis?${query({
        doctor_id: doctorId,
      })}`,
    ),
  ])
}

export default function ResultadoPantalla() {
  const [doctorId, setDoctorId] = useMockActor('medico_tratante')
  const [searchParams] = useSearchParams()
  const requestedStudyId = Number(searchParams.get('study_id'))
  const [results, setResults] = useState<ResultSummary[]>([])
  const [selected, setSelected] = useState<ResultDetail | null>(null)
  const [pathologies, setPathologies] = useState<Pathology[]>([])
  const [pathology, setPathology] = useState('')
  const [preview, setPreview] = useState<ReanalysisPreview | null>(null)
  const [request, setRequest] = useState<ReanalysisRequest | null>(null)
  // The first load starts with the screen.
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  // Another doctor: what was on the screen belongs to the previous one.
  const [shownDoctorId, setShownDoctorId] = useState(doctorId)
  if (doctorId !== shownDoctorId) {
    setShownDoctorId(doctorId)
    setLoading(true)
    setSelected(null)
    setResults([])
    setPreview(null)
    setRequest(null)
    setPathology('')
    setError('')
    setSuccess('')
  }

  // The URL asks to open a study as soon as the list has it.
  const openTarget =
    Number.isSafeInteger(requestedStudyId) &&
    requestedStudyId > 0 &&
    !loading &&
    results.some((result) => result.study_id === requestedStudyId)
      ? requestedStudyId
      : null
  const [opened, setOpened] = useState<{
    target: number | null
    doctorId: string
    results: ResultSummary[]
  }>({ target: null, doctorId, results })
  if (
    openTarget !== null &&
    (opened.target !== openTarget || opened.doctorId !== doctorId || opened.results !== results)
  ) {
    // What opening a study does first: show that it is busy and clear the previous one.
    setOpened({ target: openTarget, doctorId, results })
    setBusy(true)
    setError('')
    setSuccess('')
    setSelected(null)
    setPreview(null)
    setRequest(null)
    setPathology('')
  }

  useEffect(() => {
    let cancelled = false

    Promise.all([
      api<ResultSummary[]>(
        `/bioinformatics/results?${query({
          role: 'medico_tratante',
          actor_id: doctorId,
        })}`,
      ),
      api<Pathology[]>('/bioinformatics/reanalysis/pathologies'),
    ])
      .then(([resultData, pathologyData]) => {
        if (cancelled) return
        setResults(resultData)
        setPathologies(pathologyData)
      })
      .catch((caught) => {
        if (!cancelled) setError(errorMessage(caught))
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })

    return () => {
      cancelled = true
    }
  }, [doctorId])

  async function viewResult(studyId: number) {
    setBusy(true)
    setError('')
    setSuccess('')
    setSelected(null)
    setPreview(null)
    setRequest(null)
    setPathology('')

    try {
      const [detail, existingRequest] = await fetchResultAndRequest(studyId, doctorId)

      setSelected(detail)
      setRequest(existingRequest)
    } catch (caught) {
      setError(errorMessage(caught))
    } finally {
      setBusy(false)
    }
  }
  // Opens the study the URL asks for, like viewResult does after it clears the screen.
  useEffect(() => {
    if (openTarget === null) return
    const studyId = openTarget

    async function openRequested() {
      try {
        const [detail, existingRequest] = await fetchResultAndRequest(studyId, doctorId)

        setSelected(detail)
        setRequest(existingRequest)
      } catch (caught) {
        setError(errorMessage(caught))
      } finally {
        setBusy(false)
      }
    }

    void openRequested()
  }, [openTarget, doctorId, results])

  async function downloadPdf(studyId: number) {
    setError('')

    try {
      const response = await fetch(
        `${API_URL}/bioinformatics/results/${studyId}/pdf?${query({
          role: 'medico_tratante',
          actor_id: doctorId,
        })}`,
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
      setError(errorMessage(caught))
    }
  }

  async function previewReanalysis() {
    if (!selected || !pathology) return

    setBusy(true)
    setError('')
    setSuccess('')
    setPreview(null)

    try {
      const data = await api<ReanalysisPreview>(
        `/bioinformatics/studies/${selected.study_id}/reanalysis/preview?${query({
          doctor_id: doctorId,
          pathology,
        })}`,
      )
      setPreview(data)
    } catch (caught) {
      setError(errorMessage(caught))
    } finally {
      setBusy(false)
    }
  }

  async function submitReanalysis() {
    if (!selected || !preview?.can_request) return

    setBusy(true)
    setError('')
    setSuccess('')

    try {
      const data = await api<ReanalysisRequest>(
        `/bioinformatics/studies/${selected.study_id}/reanalysis`,
        {
          method: 'POST',
          ...json({
            doctor_id: doctorId,
            pathology: preview.pathology,
          }),
        },
      )

      setRequest(data)
      setPreview(null)
      setSuccess('La solicitud de reanálisis quedó registrada.')
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 409) {
        setPreview(null)
      }
      setError(errorMessage(caught))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="space-y-6">
      <PageHeader
        title="Resultado del estudio"
        reference="Escenarios 37 y 39 · M8-RF6 y M8-RF8"
        description="Consultá resultados y solicitá un reanálisis."
      />

      <div className="max-w-md rounded-card border border-hair bg-panel shadow-card p-4">
        <label htmlFor="result-doctor" className="block text-sm font-medium">
          Médico tratante de prueba
        </label>
        <select
          id="result-doctor"
          value={doctorId}
          disabled={busy}
          onChange={(event) => setDoctorId(event.target.value)}
          className={FIELD_CLASS}
        >
          {DOCTORS.map((doctor) => (
            <option key={doctor.id} value={doctor.id}>
              {doctor.name}
            </option>
          ))}
        </select>
      </div>

      {error && <Alert kind="error">{error}</Alert>}

      {success && <Alert kind="success">{success}</Alert>}

      <div className="rounded-card border border-hair bg-panel shadow-card p-5">
        <h2 className="mb-4 text-lg font-semibold">Resultados disponibles</h2>

        {loading && <LoadingRows rows={3} label="Cargando..." />}

        {!loading && results.length === 0 && !error && (
          <p className="text-sm text-muted">No hay resultados disponibles para este médico.</p>
        )}

        <div className="space-y-2">
          {results.map((result) => (
            <div
              key={result.study_id}
              className="flex flex-wrap items-center justify-between gap-3 rounded-control bg-panel-2 p-3"
            >
              <div>
                <p className="font-medium">Estudio #{result.study_id}</p>
                <p className="text-sm text-muted">
                  {result.negative
                    ? 'Sin variantes registradas'
                    : `${result.variant_count} variante(s) registrada(s)`}
                </p>
              </div>

              <Button
                variant="secondary"

                disabled={busy || loading}
                onClick={() => void viewResult(result.study_id)}
              >
                Ver resultado
              </Button>
            </div>
          ))}
        </div>
      </div>

      {selected && (
        <>
          <div className="space-y-4 rounded-card border border-hair bg-panel shadow-card p-5">
            <h2 className="text-lg font-semibold">
              Resultado original del estudio #{selected.study_id}
            </h2>

            <p className="text-sm">
              <strong>Estado:</strong> Resultado disponible
            </p>

            <p className="text-sm">
              <strong>Finalizado:</strong> {new Date(selected.completed_at).toLocaleString('es-AR')}
            </p>

            {selected.negative ? (
              <p className="text-sm">No se registraron variantes en el análisis simulado.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b">
                      <th className={TH_CLASS}>Gen</th>
                      <th className={TH_CLASS}>Variante</th>
                      <th className={TH_CLASS}>Clasificación</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(selected.variants ?? []).map((variant) => (
                      <tr key={`${variant.gene}:${variant.variant}`} className="border-b">
                        <td className={TD_CLASS}>{variant.gene}</td>
                        <td className={TD_CLASS}>{variant.variant}</td>
                        <td className={TD_CLASS}>{variant.classification}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            <Button onClick={() => void downloadPdf(selected.study_id)}>
              Descargar PDF original
            </Button>
          </div>

          <div className="space-y-4 rounded-card border border-hair bg-panel shadow-card p-5">
            <h2 className="text-lg font-semibold">Solicitar reanálisis</h2>

            <p className="text-sm text-muted">
              Seleccioná una nueva patología sospechada. Se reutilizarán los datos crudos originales
              y se excluirán los genes previamente analizados.
            </p>

            {request ? (
              <div className="space-y-2 rounded-control bg-panel-2 p-4">
                <p className="font-medium">Solicitud #{request.id} registrada</p>
                <p className="text-sm">
                  <strong>Patología:</strong> {request.pathology}
                </p>
                <p className="text-sm">
                  <strong>Genes pendientes:</strong> {request.pending_genes.join(', ')}
                </p>
                <p className="text-sm">
                  <strong>Fecha:</strong> {new Date(request.requested_at).toLocaleString('es-AR')}
                </p>
                <p className="text-sm">
                  Pendiente de definición del flujo posterior. No se generó un cobro ni un nuevo
                  resultado.
                </p>
              </div>
            ) : (
              <>
                <div className="max-w-md">
                  <label htmlFor="reanalysis-pathology" className="block text-sm font-medium">
                    Nueva patología sospechada
                  </label>

                  <select
                    id="reanalysis-pathology"
                    value={pathology}
                    disabled={busy}
                    onChange={(event) => {
                      setPathology(event.target.value)
                      setPreview(null)
                      setSuccess('')
                    }}
                    className={FIELD_CLASS}
                  >
                    <option value="">Seleccionar patología</option>
                    {pathologies.map((item) => (
                      <option key={item.name} value={item.name}>
                        {item.name}
                      </option>
                    ))}
                  </select>
                </div>

                <Button
                  variant="secondary"

                  disabled={!pathology || busy}
                  onClick={() => void previewReanalysis()}
                >
                  Consultar genes
                </Button>

                {preview && (
                  <div className="space-y-3 rounded-control bg-panel-2 p-4">
                    <p className="text-sm">
                      <strong>Genes de la nueva patología:</strong>{' '}
                      {preview.candidate_genes.join(', ')}
                    </p>

                    <p className="text-sm">
                      <strong>Genes ya analizados:</strong>{' '}
                      {preview.analyzed_genes.join(', ') || 'Ninguno'}
                    </p>

                    <p className="text-sm">
                      <strong>Genes excluidos:</strong>{' '}
                      {preview.excluded_genes.join(', ') || 'Ninguno'}
                    </p>

                    <p className="text-sm">
                      <strong>Genes nuevos por analizar:</strong>{' '}
                      {preview.pending_genes.join(', ') || 'Ninguno'}
                    </p>

                    {!preview.pending_genes.length && (
                      <p className="text-sm text-warn">
                        No hay genes nuevos. No se puede solicitar este reanálisis.
                      </p>
                    )}

                    {preview.has_pending_request && (
                      <p className="text-sm text-warn">
                        Ya existe una solicitud para este estudio.
                      </p>
                    )}

                    <Button
                      disabled={!preview.can_request || busy}
                      onClick={() => void submitReanalysis()}
                    >
                      Confirmar solicitud de reanálisis
                    </Button>
                  </div>
                )}
              </>
            )}

            <p className="text-xs text-muted">
              Simulación de desarrollo. Las asociaciones entre patologías y genes son ficticias y no
              tienen validez clínica.
            </p>
          </div>
        </>
      )}
    </section>
  )
}
