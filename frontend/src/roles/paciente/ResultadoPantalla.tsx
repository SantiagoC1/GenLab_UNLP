import { useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { errorMessage } from '../../lib/api'
import {
  usePatientStudies,
  type StudyListItem,
} from '../../lib/studies'
import {
  getPatientResultAvailability,
  downloadPatientResult,
} from '../../lib/bioinformatics'
import { Alert } from '../../components/Alert'
import { Button } from '../../components/Button'
import { LoadingRows } from '../../components/Skeleton'
import { PageHeader } from '../../components/PageHeader'

export default function ResultadoPantalla() {
  const [searchParams] = useSearchParams()

  const requestedStudyId = Number(
    searchParams.get('study_id'),
  )

  const studiesQuery = usePatientStudies()

  const [results, setResults] = useState<StudyListItem[]>([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [downloadError, setDownloadError] = useState('')
  const [downloading, setDownloading] = useState<number | null>(null)
  const [refreshCount, setRefreshCount] = useState(0)

  const downloadLock = useRef(false)

  useEffect(() => {
    if (!studiesQuery.data) return

    let cancelled = false

    async function loadResults() {
      setLoading(true)
      setLoadError('')

      try {
        const studies = studiesQuery.data ?? []

        const responses = await Promise.allSettled(
          studies.map(async (study) => ({
            study,
            availability:
              await getPatientResultAvailability(study.id),
          })),
        )

        if (cancelled) return

        const availableResults: StudyListItem[] = []
        let failed = false

        for (const response of responses) {
          if (response.status === 'rejected') {
            failed = true
            continue
          }

          if (response.value.availability.has_result) {
            availableResults.push(response.value.study)
          }
        }

        availableResults.sort(
          (first, second) =>
            new Date(second.state_changed_at).getTime() -
            new Date(first.state_changed_at).getTime(),
        )

        setResults(availableResults)

        if (failed) {
          setLoadError(
            'No se pudieron consultar todos los resultados. Volvé a intentarlo.',
          )
        }
      } catch (caught) {
        if (!cancelled) {
          setLoadError(errorMessage(caught))
        }
      } finally {
        if (!cancelled) {
          setLoading(false)
        }
      }
    }

    void loadResults()

    return () => {
      cancelled = true
    }
  }, [studiesQuery.data, refreshCount])

  async function refreshResults() {
    setLoadError('')
    setDownloadError('')
    setLoading(true)

    const response = await studiesQuery.refetch()

    if (response.isError) {
      setLoading(false)
      return
    }

    setRefreshCount((current) => current + 1)
  }

  async function downloadPdf(studyId: number) {
    if (downloadLock.current) return

    downloadLock.current = true

    setDownloading(studyId)
    setDownloadError('')

    try {
      await downloadPatientResult(studyId)
    } catch (caught) {
      setDownloadError(errorMessage(caught))
    } finally {
      downloadLock.current = false
      setDownloading(null)
    }
  }

  const isLoading =
    studiesQuery.isLoading ||
    (!studiesQuery.isError && loading)

  return (
    <section className="space-y-6">
      <PageHeader
        title="Descargar el resultado del estudio"
        reference="Escenario 38 · M8-RF7"
        description="Consultá y descargá tus informes desde la plataforma."
      />

      {studiesQuery.isError && (
        <Alert kind="error">
          {errorMessage(studiesQuery.error)}
        </Alert>
      )}

      {loadError && (
        <Alert kind="error">{loadError}</Alert>
      )}

      {downloadError && (
        <Alert kind="error">{downloadError}</Alert>
      )}

      <div className="rounded-card border border-hair bg-panel shadow-card p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-lg font-semibold">
            Mis resultados disponibles
          </h2>

          <Button
            variant="secondary"
            disabled={
              isLoading ||
              studiesQuery.isFetching ||
              downloading !== null
            }
            onClick={() => void refreshResults()}
          >
            Actualizar
          </Button>
        </div>

        {isLoading && (
          <LoadingRows rows={3} label="Cargando resultados..." />
        )}

        {!isLoading &&
          !studiesQuery.isError &&
          !loadError &&
          results.length === 0 && (
            <p className="text-sm text-muted">
              Todavía no hay resultados disponibles.
              Podrás descargar el informe cuando
              finalice el análisis de tu estudio.
            </p>
          )}

        <div className="space-y-3">
          {results.map((study) => (
            <div
              key={study.id}
              className={`flex flex-wrap items-center justify-between gap-3 rounded-control border p-4 ${
                study.id === requestedStudyId
                  ? 'border-brand bg-brand-soft'
                  : 'border-hair bg-panel-2'
              }`}
            >
              <div className="space-y-1">
                <p className="font-medium">
                  Estudio #{study.id}
                </p>

                <p className="text-sm">
                  Paciente: {study.patient_name}
                </p>

                {study.pathologies.length > 0 && (
                  <p className="text-sm text-muted">
                    {study.pathologies.join(', ')}
                  </p>
                )}

                <p className="text-sm text-muted">
                  Resultado disponible
                </p>
              </div>

              <Button
                disabled={isLoading || downloading !== null}
                onClick={() => void downloadPdf(study.id)}
              >
                {downloading === study.id
                  ? 'Descargando...'
                  : 'Descargar PDF'}
              </Button>
            </div>
          ))}
        </div>

        {!isLoading &&
          !studiesQuery.isError &&
          !loadError &&
          requestedStudyId > 0 &&
          !results.some(
            (study) => study.id === requestedStudyId,
          ) && (
            <p className="mt-4 text-sm text-muted">
              El resultado del estudio solicitado
              todavía no está disponible.
            </p>
          )}
      </div>

      <p className="text-sm text-muted">
        Los informes están disponibles mediante tu cuenta
        de GenLab. Consultá con tu médico tratante
        para interpretar los resultados.
      </p>
    </section>
  )
}