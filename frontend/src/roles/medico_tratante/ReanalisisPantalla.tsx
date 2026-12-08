import { useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { ApiError, errorMessage } from '../../lib/api'
import { useDoctorStudies } from '../../lib/studies'
import {
  listReanalysisPathologies,
  previewReanalysis,
  requestReanalysis,
  getReanalysisRequest,
  type ReanalysisPathology,
  type ReanalysisPreview,
  type ReanalysisRequest,
} from '../../lib/bioinformatics'
import { FIELD_CLASS } from '../../components/TextField'
import { Alert } from '../../components/Alert'
import { Button } from '../../components/Button'
import { LoadingRows } from '../../components/Skeleton'
import { PageHeader } from '../../components/PageHeader'

interface ReanalysisFormProps {
  studyId: number
}

function ReanalysisForm({ studyId }: ReanalysisFormProps) {
  const [pathologies, setPathologies] = useState<
    ReanalysisPathology[]
  >([])

  const [pathologyCode, setPathologyCode] = useState('')

  const [preview, setPreview] =
    useState<ReanalysisPreview | null>(null)

  const [request, setRequest] =
    useState<ReanalysisRequest | null>(null)

  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [ready, setReady] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [refreshCount, setRefreshCount] = useState(0)

  const operationLock = useRef(false)

  useEffect(() => {
    let cancelled = false

    async function loadData() {
      setLoading(true)
      setReady(false)
      setError('')
      setPreview(null)

      try {
        const existingRequest =
          await getReanalysisRequest(studyId)

        if (cancelled) return

        setRequest(existingRequest)

        if (!existingRequest) {
          const catalog =
            await listReanalysisPathologies()

          if (cancelled) return

          setPathologies(catalog)
        }

        setReady(true)
      } catch (caught) {
        if (!cancelled) {
          setError(errorMessage(caught))
        }
      } finally {
        if (!cancelled) {
          setLoading(false)
        }
      }
    }

    void loadData()

    return () => {
      cancelled = true
    }
  }, [studyId, refreshCount])

  async function consultGenes() {
    if (
      !pathologyCode ||
      !ready ||
      operationLock.current
    ) {
      return
    }

    operationLock.current = true

    setBusy(true)
    setError('')
    setSuccess('')
    setPreview(null)

    try {
      const response = await previewReanalysis(
        studyId,
        pathologyCode,
      )

      setPreview(response)

      if (response.has_pending_request) {
        const existingRequest =
          await getReanalysisRequest(studyId)

        setRequest(existingRequest)
      }
    } catch (caught) {
      setError(errorMessage(caught))
    } finally {
      operationLock.current = false
      setBusy(false)
    }
  }

  async function submitRequest() {
    if (
      !preview?.can_request ||
      preview.pathology_code !== pathologyCode ||
      operationLock.current
    ) {
      return
    }

    operationLock.current = true

    setBusy(true)
    setError('')
    setSuccess('')

    try {
      const response = await requestReanalysis(
        studyId,
        preview.pathology_code,
      )

      setRequest(response)
      setPreview(null)

      setSuccess(
        'La solicitud de reanálisis quedó registrada correctamente.',
      )
    } catch (caught) {
      setPreview(null)
      setError(errorMessage(caught))

      try {
        const existingRequest =
          await getReanalysisRequest(studyId)

        if (existingRequest) {
          setRequest(existingRequest)
          setError('')

          setSuccess(
            'La solicitud de reanálisis se encuentra registrada.',
          )
        } else if (
          caught instanceof ApiError &&
          caught.status === 409
        ) {
          setSuccess('')
        }
      } catch {
        setReady(false)

        setError(
          'No se pudo confirmar el estado de la solicitud. Actualizá la información antes de volver a intentarlo.',
        )
      }
    } finally {
      operationLock.current = false
      setBusy(false)
    }
  }

  return (
    <div className="space-y-5 rounded-card border border-hair bg-panel shadow-card p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg font-semibold">
          Reanálisis del estudio #{studyId}
        </h2>

        <Button
          variant="secondary"
          disabled={busy || loading}
          onClick={() => {
            setSuccess('')
            setRefreshCount((current) => current + 1)
          }}
        >
          Actualizar
        </Button>
      </div>

      <p className="text-sm text-muted">
        Seleccioná una nueva patología sospechada.
        Se reutilizarán los datos crudos existentes
        y se excluirán los genes previamente analizados.
      </p>

      {error && <Alert kind="error">{error}</Alert>}

      {success && (
        <Alert kind="success">{success}</Alert>
      )}

      {loading && (
        <LoadingRows rows={3} label="Cargando información..." />
      )}

      {!loading && request && (
        <div className="space-y-3 rounded-control border border-hair bg-panel-2 p-4">
          <p className="font-semibold">
            Solicitud #{request.id} registrada
          </p>

          <p className="text-sm">
            <strong>Patología:</strong>{' '}
            {request.pathology_name}
          </p>

          <p className="text-sm">
            <strong>Genes de la patología:</strong>{' '}
            {request.candidate_genes.join(', ') || 'Ninguno'}
          </p>

          <p className="text-sm">
            <strong>Genes excluidos:</strong>{' '}
            {request.excluded_genes.join(', ') || 'Ninguno'}
          </p>

          <p className="text-sm">
            <strong>Genes pendientes de análisis:</strong>{' '}
            {request.pending_genes.join(', ') || 'Ninguno'}
          </p>

          <p className="text-sm">
            <strong>Fecha de solicitud:</strong>{' '}
            {new Date(request.requested_at).toLocaleString('es-AR')}
          </p>

          <p className="text-sm">
            <strong>Nueva extracción:</strong> No requerida
          </p>

          <p className="text-sm">
            <strong>Estado:</strong> Pendiente de definición
          </p>

          <Alert kind="info">
            La solicitud fue registrada. Todavía no se inició
            un nuevo análisis ni se generó un cobro.
          </Alert>
        </div>
      )}

      {!loading && ready && !request && (
        <>
          <div className="max-w-md space-y-2">
            <label
              htmlFor="reanalysis-pathology"
              className="block text-sm font-medium"
            >
              Nueva patología sospechada
            </label>

            <select
              id="reanalysis-pathology"
              className={FIELD_CLASS}
              value={pathologyCode}
              disabled={busy}
              onChange={(event) => {
                setPathologyCode(event.target.value)
                setPreview(null)
                setError('')
                setSuccess('')
              }}
            >
              <option value="">
                Seleccionar patología
              </option>

              {pathologies.map((pathology) => (
                <option
                  key={pathology.code}
                  value={pathology.code}
                >
                  {pathology.name}
                </option>
              ))}
            </select>
          </div>

          {pathologies.length === 0 && (
            <p className="text-sm text-muted">
              No hay patologías disponibles para consultar.
            </p>
          )}

          <Button
            variant="secondary"
            disabled={!pathologyCode || busy}
            onClick={() => void consultGenes()}
          >
            {busy && !preview
              ? 'Consultando...'
              : 'Consultar genes'}
          </Button>

          {preview && (
            <div className="space-y-4 rounded-control border border-hair bg-panel-2 p-4">
              <p className="font-medium">
                {preview.pathology_name}
              </p>

              <p className="text-sm">
                <strong>Genes de la nueva patología:</strong>{' '}
                {preview.candidate_genes.join(', ') || 'Ninguno'}
              </p>

              <p className="text-sm">
                <strong>Genes previamente analizados:</strong>{' '}
                {preview.analyzed_genes.join(', ') || 'Ninguno'}
              </p>

              <p className="text-sm">
                <strong>Genes excluidos del reanálisis:</strong>{' '}
                {preview.excluded_genes.join(', ') || 'Ninguno'}
              </p>

              <p className="text-sm">
                <strong>Genes nuevos por analizar:</strong>{' '}
                {preview.pending_genes.join(', ') || 'Ninguno'}
              </p>

              {preview.pending_genes.length === 0 && (
                <p className="text-sm text-warn">
                  No hay genes nuevos para analizar.
                  No se puede solicitar este reanálisis.
                </p>
              )}

              {preview.has_pending_request && (
                <p className="text-sm text-warn">
                  Ya existe una solicitud pendiente para este estudio.
                </p>
              )}

              {!preview.can_request &&
                preview.pending_genes.length > 0 &&
                !preview.has_pending_request && (
                  <p className="text-sm text-warn">
                    El estudio no reúne las condiciones
                    necesarias para solicitar el reanálisis.
                  </p>
                )}

              <Button
                disabled={!preview.can_request || busy}
                onClick={() => void submitRequest()}
              >
                {busy
                  ? 'Registrando solicitud...'
                  : 'Confirmar solicitud de reanálisis'}
              </Button>
            </div>
          )}
        </>
      )}

      <Link
        to={`/medico_tratante/resultado?study_id=${studyId}`}
        className="inline-block text-sm font-medium text-brand hover:underline"
      >
        Volver al resultado del estudio
      </Link>
    </div>
  )
}

export default function ReanalisisPantalla() {
  const [searchParams, setSearchParams] = useSearchParams()

  const studiesQuery = useDoctorStudies()

  const requestedStudyId = Number(
    searchParams.get('study_id'),
  )

  const eligibleStudies = (studiesQuery.data ?? []).filter(
    (study) => study.state === 'ResultadoDisponible',
  )

  const selectedStudy = eligibleStudies.find(
    (study) => study.id === requestedStudyId,
  )

  return (
    <section className="space-y-6">
      <PageHeader
        title="Solicitar el reanálisis de un estudio"
        reference="Escenario 39 · M8-RF8"
        description="Solicitá el análisis de nuevos genes sin realizar otra extracción."
      />

      {studiesQuery.isError && (
        <Alert kind="error">
          {errorMessage(studiesQuery.error)}
        </Alert>
      )}

      <div className="space-y-4 rounded-card border border-hair bg-panel shadow-card p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-lg font-semibold">
            Seleccionar estudio
          </h2>

          <Button
            variant="secondary"
            disabled={studiesQuery.isFetching}
            onClick={() => void studiesQuery.refetch()}
          >
            Actualizar estudios
          </Button>
        </div>

        {studiesQuery.isLoading && (
          <LoadingRows rows={3} label="Cargando estudios..." />
        )}

        {!studiesQuery.isLoading &&
          !studiesQuery.isError &&
          eligibleStudies.length === 0 && (
            <p className="text-sm text-muted">
              No hay estudios finalizados disponibles
              para solicitar un reanálisis.
            </p>
          )}

        {eligibleStudies.length > 0 && (
          <div className="max-w-lg space-y-2">
            <label
              htmlFor="reanalysis-study"
              className="block text-sm font-medium"
            >
              Estudio
            </label>

            <select
              id="reanalysis-study"
              className={FIELD_CLASS}
              value={selectedStudy?.id ?? ''}
              onChange={(event) => {
                if (event.target.value) {
                  setSearchParams({
                    study_id: event.target.value,
                  })
                } else {
                  setSearchParams({})
                }
              }}
            >
              <option value="">
                Seleccionar estudio
              </option>

              {eligibleStudies.map((study) => (
                <option key={study.id} value={study.id}>
                  Estudio #{study.id} — {study.patient_name}
                </option>
              ))}
            </select>
          </div>
        )}

        {!studiesQuery.isLoading &&
          !studiesQuery.isError &&
          requestedStudyId > 0 &&
          !selectedStudy && (
            <p className="text-sm text-muted">
              El estudio solicitado no está disponible
              para reanálisis.
            </p>
          )}
      </div>

      {selectedStudy && (
        <ReanalysisForm
          key={selectedStudy.id}
          studyId={selectedStudy.id}
        />
      )}
    </section>
  )
}