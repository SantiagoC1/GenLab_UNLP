import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { ApiError, errorMessage } from '../../lib/api'
import { useDoctorStudies } from '../../lib/studies'
import {
  getPhysicianResult,
  downloadPhysicianResult,
  type StudyResult,
} from '../../lib/bioinformatics'
import { TD_CLASS, TH_CLASS } from '../../components/Table'
import { Alert } from '../../components/Alert'
import { Button } from '../../components/Button'
import { LoadingRows } from '../../components/Skeleton'
import { PageHeader } from '../../components/PageHeader'

export default function ResultadoPantalla() {
  const [searchParams, setSearchParams] = useSearchParams()

  const requestedStudyId = Number(
    searchParams.get('study_id'),
  )

  const studiesQuery = useDoctorStudies()

  const [results, setResults] = useState<StudyResult[]>([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [downloadError, setDownloadError] = useState('')
  const [downloading, setDownloading] = useState<number | null>(null)
  const [refreshCount, setRefreshCount] = useState(0)

  const selected = results.find(
    (result) => result.study_id === requestedStudyId,
  )

  useEffect(() => {
    if (!studiesQuery.data) return

    let cancelled = false

    async function loadResults() {
      setLoading(true)
      setLoadError('')

      try {
        const studies = studiesQuery.data ?? []

        const responses = await Promise.allSettled(
          studies.map((study) =>
            getPhysicianResult(study.id),
          ),
        )

        if (cancelled) return

        const availableResults: StudyResult[] = []
        let failed = false

        for (const response of responses) {
          if (response.status === 'fulfilled') {
            if (response.value.has_result) {
              availableResults.push(response.value)
            }

            continue
          }

          const error = response.reason

          if (
            error instanceof ApiError &&
            error.status === 404 &&
            error.code === 'result_not_available'
          ) {
            continue
          }

          failed = true
        }

        availableResults.sort(
          (first, second) =>
            new Date(second.finished_at).getTime() -
            new Date(first.finished_at).getTime(),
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

  function viewResult(studyId: number) {
    setDownloadError('')

    setSearchParams({
      study_id: String(studyId),
    })
  }

  async function refreshResults() {
    setDownloadError('')
    setLoadError('')
    setLoading(true)

    const response = await studiesQuery.refetch()

    if (response.isError) {
      setLoading(false)
      return
    }

    setRefreshCount((current) => current + 1)
  }

  async function downloadPdf(studyId: number) {
    if (downloading !== null) return

    setDownloading(studyId)
    setDownloadError('')

    try {
      await downloadPhysicianResult(studyId)
    } catch (caught) {
      setDownloadError(errorMessage(caught))
    } finally {
      setDownloading(null)
    }
  }

  const isLoading =
    studiesQuery.isLoading ||
    (!studiesQuery.isError && loading)

  return (
    <section className="space-y-6">
      <PageHeader
        title="Resultado del estudio"
        reference="Escenario 37 · M8-RF6"
        description="Consultá los resultados de los estudios que solicitaste."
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
            Resultados disponibles
          </h2>

          <Button
            variant="secondary"
            disabled={isLoading || studiesQuery.isFetching}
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
            </p>
          )}

        <div className="space-y-3">
          {results.map((result) => {
            const study = studiesQuery.data?.find(
              (item) => item.id === result.study_id,
            )

            return (
              <div
                key={result.study_id}
                className={`flex flex-wrap items-center justify-between gap-3 rounded-control border p-4 ${
                  result.study_id === requestedStudyId
                    ? 'border-brand bg-brand-soft'
                    : 'border-hair bg-panel-2'
                }`}
              >
                <div className="space-y-1">
                  <p className="font-medium">
                    Estudio #{result.study_id}
                  </p>

                  {study && (
                    <>
                      <p className="text-sm">
                        Paciente: {study.patient_name}
                      </p>

                      <p className="text-sm text-muted">
                        {study.pathologies.join(', ')}
                      </p>
                    </>
                  )}

                  <p className="text-sm text-muted">
                    {result.outcome === 'Negativo'
                      ? 'Sin variantes registradas'
                      : `Variantes registradas: ${result.variants.length}`}
                  </p>
                </div>

                <Button
                  variant="secondary"
                  disabled={isLoading}
                  onClick={() => viewResult(result.study_id)}
                >
                  Ver resultado
                </Button>
              </div>
            )
          })}
        </div>
      </div>

      {!isLoading &&
        !studiesQuery.isError &&
        !loadError &&
        requestedStudyId > 0 &&
        !selected && (
          <p className="text-sm text-muted">
            El resultado del estudio solicitado no está disponible.
          </p>
        )}

      {selected && !isLoading && (
        <div className="space-y-5 rounded-card border border-hair bg-panel shadow-card p-5">
          <h2 className="text-lg font-semibold">
            Resultado del estudio #{selected.study_id}
          </h2>

          <div className="space-y-2 text-sm">
            <p>
              <strong>Estado:</strong> Resultado disponible
            </p>

            <p>
              <strong>Resultado del análisis:</strong>{' '}
              {selected.outcome === 'Negativo'
                ? 'Sin variantes registradas'
                : 'Con variantes registradas'}
            </p>

            <p>
              <strong>Finalizado:</strong>{' '}
              {new Date(selected.finished_at).toLocaleString('es-AR')}
            </p>
          </div>

          {selected.variants.length === 0 ? (
            <p className="rounded-control bg-panel-2 p-4 text-sm">
              No se registraron variantes en el análisis.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b">
                    <th className={TH_CLASS}>Gen</th>
                    <th className={TH_CLASS}>Variante</th>
                    <th className={TH_CLASS}>Clasificación</th>
                    <th className={TH_CLASS}>Copias</th>
                  </tr>
                </thead>

                <tbody>
                  {selected.variants.map((variant) => (
                    <tr key={variant.id} className="border-b">
                      <td className={TD_CLASS}>
                        {variant.gene}
                      </td>

                      <td className={TD_CLASS}>
                        {variant.variant}
                      </td>

                      <td className={TD_CLASS}>
                        {variant.classification}
                      </td>

                      <td className={TD_CLASS}>
                        {variant.copies}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <div className="flex flex-wrap items-center gap-3">
            <Button
              disabled={
                !selected.has_result ||
                downloading !== null
              }
              onClick={() => void downloadPdf(selected.study_id)}
            >
              {downloading === selected.study_id
                ? 'Descargando...'
                : 'Descargar informe PDF'}
            </Button>

            <Link
              to={`/medico_tratante/reanalisis?study_id=${selected.study_id}`}
              className="rounded-control border border-hair px-4 py-2 text-sm font-medium hover:bg-panel-2"
            >
              Solicitar reanálisis
            </Link>
          </div>
        </div>
      )}
    </section>
  )
}