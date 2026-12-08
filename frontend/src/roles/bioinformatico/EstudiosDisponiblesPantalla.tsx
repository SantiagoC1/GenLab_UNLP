import { useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query'
import { errorMessage } from '../../lib/api'
import {
  assignStudy,
  listAvailableStudies,
  listAssignedAnalyses,
  type AvailableStudy,
} from '../../lib/bioinformatics'
import { Button } from '../../components/Button'
import { Modal } from '../../components/Modal'
import { LoadingRows } from '../../components/Skeleton'
import { PageHeader } from '../../components/PageHeader'
import { Alert } from '../../components/Alert'
import { Card } from '../../components/Card'
import { EmptyState } from '../../components/EmptyState'
import { ErrorState } from '../../components/ErrorState'
import { TD_CLASS, TH_CLASS } from '../../components/Table'

const AVAILABLE_STUDIES_KEY = [
  'bioinformatics',
  'available-studies',
]

const ASSIGNED_ANALYSES_KEY = [
  'bioinformatics',
  'assigned-analyses',
]

function formatDate(value: string): string {
  return new Date(value).toLocaleString('es-AR')
}

export default function EstudiosDisponiblesPantalla() {
  const queryClient = useQueryClient()
  const assignmentLock = useRef(false)
  const [searchParams, setSearchParams] = useSearchParams()

  const requestedStudy = searchParams.get('study_id')
  const requestedStudyId = Number(requestedStudy)

  const hasRequestedStudy = requestedStudy !== null

  const isValidRequestedStudy =
    hasRequestedStudy &&
    Number.isSafeInteger(requestedStudyId) &&
    requestedStudyId > 0

  const [selectedStudy, setSelectedStudy] =
    useState<AvailableStudy | null>(null)

  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  const availableStudies = useQuery({
    queryKey: AVAILABLE_STUDIES_KEY,
    queryFn: listAvailableStudies,
    retry: false,
  })

  const assignedAnalyses = useQuery({
    queryKey: ASSIGNED_ANALYSES_KEY,
    queryFn: listAssignedAnalyses,
    retry: false,
  })

  const visibleAvailableStudies =
    (availableStudies.data ?? []).filter(
      (study) =>
        !hasRequestedStudy ||
        (isValidRequestedStudy &&
          study.id === requestedStudyId),
    )

  const visibleAssignedAnalyses =
    (assignedAnalyses.data ?? []).filter(
      (analysis) =>
        !hasRequestedStudy ||
        (isValidRequestedStudy &&
          analysis.study_id === requestedStudyId),
    )

  const requestedStudyNotFound =
    isValidRequestedStudy &&
    availableStudies.isSuccess &&
    assignedAnalyses.isSuccess &&
    visibleAvailableStudies.length === 0 &&
    visibleAssignedAnalyses.length === 0

  const assignment = useMutation({
    mutationFn: assignStudy,

    onSuccess: (analysis) => {
      setSelectedStudy(null)

      setSuccess(
        `El estudio #${analysis.study_id} fue asignado ` +
          'correctamente. Ya podés comenzar su análisis.',
      )

      queryClient.setQueryData<AvailableStudy[]>(
        AVAILABLE_STUDIES_KEY,
        (current) =>
          current?.filter(
            (study) => study.id !== analysis.study_id,
          ),
      )

      void queryClient.invalidateQueries({
        queryKey: ['bioinformatics'],
      })

      void queryClient.invalidateQueries({
        queryKey: ['studies'],
      })
    },

    onError: (caughtError) => {
      setSelectedStudy(null)
      setError(errorMessage(caughtError))

      void queryClient.invalidateQueries({
        queryKey: ['bioinformatics'],
      })
    },

    onSettled: () => {
      assignmentLock.current = false
    },
  })

  function refreshStudies() {
    void availableStudies.refetch()
    void assignedAnalyses.refetch()
  }

  function clearStudyFilter() {
    setSearchParams((previous) => {
      const next = new URLSearchParams(previous)
      next.delete('study_id')
      return next
    })
  }

  function selectStudy(study: AvailableStudy) {
    setError('')
    setSuccess('')
    setSelectedStudy(study)
  }

  function confirmAssignment() {
    if (!selectedStudy || assignmentLock.current) {
      return
    }

    assignmentLock.current = true

    setError('')
    setSuccess('')

    assignment.mutate(selectedStudy.id)
  }

  return (
    <section className="space-y-6">
      <PageHeader
        title="Estudios disponibles"
        description="Consultá los estudios disponibles y asignate aquellos que vas a analizar."
        actions={
          <Button
            variant="secondary"
            disabled={
              availableStudies.isFetching ||
              assignedAnalyses.isFetching ||
              assignment.isPending
            }
            onClick={refreshStudies}
          >
            Actualizar
          </Button>
        }
      />

      {error && (
        <Alert kind="error">{error}</Alert>
      )}

      {success && (
        <Alert kind="success">{success}</Alert>
      )}

      {hasRequestedStudy && (
        <Card className="space-y-3">
          {isValidRequestedStudy ? (
            <p className="text-sm font-medium">
              Mostrando el estudio #{requestedStudyId}.
            </p>
          ) : (
            <Alert kind="warning">
              El identificador del estudio no es válido.
            </Alert>
          )}

          {requestedStudyNotFound && (
            <Alert kind="warning">
              El estudio solicitado ya no se encuentra disponible
              ni está asignado a tu cuenta.
            </Alert>
          )}

          <Button
            variant="secondary"
            disabled={assignment.isPending}
            onClick={clearStudyFilter}
          >
            Ver todos los estudios
          </Button>
        </Card>
      )}

      <Card className="space-y-4">
        <h2 className="text-lg font-semibold text-ink">
          Estudios pendientes de asignación
        </h2>

        {availableStudies.isPending ? (
          <LoadingRows
            rows={3}
            label="Cargando estudios disponibles..."
          />
        ) : availableStudies.isError ? (
          <ErrorState
            retrying={availableStudies.isFetching}
            onRetry={() => void availableStudies.refetch()}
          >
            {errorMessage(availableStudies.error)}
          </ErrorState>
        ) : visibleAvailableStudies.length === 0 ? (
          <EmptyState>
            {hasRequestedStudy
              ? 'El estudio solicitado no está disponible para asignación.'
              : 'No hay estudios disponibles para analizar.'}
          </EmptyState>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr>
                  <th className={TH_CLASS}>Estudio</th>
                  <th className={TH_CLASS}>Prioridad</th>
                  <th className={TH_CLASS}>Genes</th>
                  <th className={TH_CLASS}>Disponible desde</th>
                  <th className={TH_CLASS}>Acciones</th>
                </tr>
              </thead>

              <tbody>
                {visibleAvailableStudies.map((study) => (
                  <tr key={study.id}>
                    <td className={TD_CLASS}>
                      #{study.id}
                    </td>

                    <td className={TD_CLASS}>
                      {study.pompe_urgent ? (
                        <span className="font-semibold text-error">
                          Pompe urgente
                        </span>
                      ) : (
                        'Normal'
                      )}
                    </td>

                    <td className={TD_CLASS}>
                      {study.genes
                        .map((item) => item.gene)
                        .join(', ') || 'No registrados'}
                    </td>

                    <td className={TD_CLASS}>
                      {formatDate(study.state_changed_at)}
                    </td>

                    <td className={TD_CLASS}>
                      <Button
                        variant="secondary"
                        disabled={assignment.isPending}
                        onClick={() => selectStudy(study)}
                      >
                        Tomar estudio
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card className="space-y-4">
        <h2 className="text-lg font-semibold text-ink">
          Mis estudios asignados
        </h2>

        {assignedAnalyses.isPending ? (
          <LoadingRows
            rows={3}
            label="Cargando estudios asignados..."
          />
        ) : assignedAnalyses.isError ? (
          <ErrorState
            retrying={assignedAnalyses.isFetching}
            onRetry={() => void assignedAnalyses.refetch()}
          >
            {errorMessage(assignedAnalyses.error)}
          </ErrorState>
        ) : visibleAssignedAnalyses.length === 0 ? (
          <EmptyState>
            {hasRequestedStudy
              ? 'El estudio solicitado no está asignado a tu cuenta.'
              : 'Todavía no tenés estudios asignados.'}
          </EmptyState>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr>
                    <th className={TH_CLASS}>Estudio</th>
                    <th className={TH_CLASS}>Análisis</th>
                    <th className={TH_CLASS}>Asignado el</th>
                    <th className={TH_CLASS}>Estado</th>
                  </tr>
                </thead>

                <tbody>
                  {visibleAssignedAnalyses.map((analysis) => (
                    <tr key={analysis.id}>
                      <td className={TD_CLASS}>
                        #{analysis.study_id}
                      </td>

                      <td className={TD_CLASS}>
                        #{analysis.id}
                      </td>

                      <td className={TD_CLASS}>
                        {formatDate(analysis.started_at)}
                      </td>

                      <td className={TD_CLASS}>
                        En análisis
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <p className="text-sm text-muted">
              Ingresá a la sección de análisis para continuar
              trabajando sobre tus estudios asignados.
            </p>
          </>
        )}
      </Card>

      <Modal
        open={selectedStudy !== null}
        title="Confirmar asignación del estudio"
        dismissible={!assignment.isPending}
        onClose={() => setSelectedStudy(null)}
        actions={
          <>
            <Button
              variant="secondary"
              disabled={assignment.isPending}
              onClick={() => setSelectedStudy(null)}
            >
              Cancelar
            </Button>

            <Button
              loading={assignment.isPending}
              onClick={confirmAssignment}
            >
              Confirmar asignación
            </Button>
          </>
        }
      >
        {selectedStudy && (
          <div className="space-y-4">
            <p>
              ¿Confirmás que querés tomar el estudio{' '}
              <strong>#{selectedStudy.id}</strong>?
            </p>

            {selectedStudy.pompe_urgent && (
              <Alert kind="warning">
                Este estudio tiene prioridad por sospecha
                urgente de enfermedad de Pompe.
              </Alert>
            )}

            <div className="rounded-control bg-panel-2 p-4">
              <p className="mb-2 font-medium">
                Genes solicitados
              </p>

              {selectedStudy.genes.length === 0 ? (
                <p className="text-sm text-muted">
                  No hay genes registrados.
                </p>
              ) : (
                <div className="flex flex-wrap gap-2">
                  {selectedStudy.genes.map((item) => (
                    <span
                      key={item.gene}
                      className="rounded-control bg-panel px-3 py-1 text-sm font-medium"
                    >
                      {item.gene}
                    </span>
                  ))}
                </div>
              )}
            </div>

            <p className="text-sm text-muted">
              El estudio quedará asignado a tu cuenta y
              dejará de estar disponible para los demás
              bioinformáticos.
            </p>
          </div>
        )}
      </Modal>
    </section>
  )
}