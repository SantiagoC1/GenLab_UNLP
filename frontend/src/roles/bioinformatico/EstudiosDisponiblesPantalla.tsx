import { useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { errorMessage } from '../../lib/api'
import {
  assignStudy,
  listAvailableStudies,
  listAssignedAnalyses,
  type Analysis,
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
import { DataTable, StatusBadge, type Column } from '../../components/ui'

const AVAILABLE_STUDIES_KEY = ['bioinformatics', 'available-studies']

const ASSIGNED_ANALYSES_KEY = ['bioinformatics', 'assigned-analyses']

function formatDate(value: string): string {
  return new Date(value).toLocaleString('es-AR')
}

const ASSIGNED_COLUMNS: Column<Analysis>[] = [
  {
    id: 'estudio',
    header: 'Estudio',
    cell: (a) => `#${a.study_id}`,
    sortValue: (a) => a.study_id,
    primary: true,
  },
  { id: 'analisis', header: 'Análisis', cell: (a) => `#${a.id}` },
  {
    id: 'asignado',
    header: 'Asignado el',
    cell: (a) => formatDate(a.started_at),
    sortValue: (a) => a.started_at,
  },
  {
    id: 'estado',
    header: 'Estado',
    cell: () => <StatusBadge kind="estudio" status="EnAnalisisPorUnBioinformatico" />,
  },
]

export default function EstudiosDisponiblesPantalla() {
  const queryClient = useQueryClient()
  const assignmentLock = useRef(false)
  const [searchParams, setSearchParams] = useSearchParams()

  const requestedStudy = searchParams.get('study_id')
  const requestedStudyId = Number(requestedStudy)

  const hasRequestedStudy = requestedStudy !== null

  const isValidRequestedStudy =
    hasRequestedStudy && Number.isSafeInteger(requestedStudyId) && requestedStudyId > 0

  const [selectedStudy, setSelectedStudy] = useState<AvailableStudy | null>(null)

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

  const visibleAvailableStudies = (availableStudies.data ?? []).filter(
    (study) => !hasRequestedStudy || (isValidRequestedStudy && study.id === requestedStudyId),
  )

  const visibleAssignedAnalyses = (assignedAnalyses.data ?? []).filter(
    (analysis) =>
      !hasRequestedStudy || (isValidRequestedStudy && analysis.study_id === requestedStudyId),
  )

  const availableColumns: Column<AvailableStudy>[] = [
    {
      id: 'estudio',
      header: 'Estudio',
      cell: (study) => `#${study.id}`,
      sortValue: (study) => study.id,
      primary: true,
    },
    {
      id: 'prioridad',
      header: 'Prioridad',
      cell: (study) =>
        study.pompe_urgent ? (
          <span className="font-semibold text-error">Pompe urgente</span>
        ) : (
          'Normal'
        ),
      sortValue: (study) => (study.pompe_urgent ? 0 : 1),
    },
    {
      id: 'genes',
      header: 'Genes',
      cell: (study) => study.genes.map((item) => item.gene).join(', ') || 'No registrados',
    },
    {
      id: 'desde',
      header: 'Disponible desde',
      cell: (study) => formatDate(study.state_changed_at),
      sortValue: (study) => study.state_changed_at,
    },
    {
      id: 'acciones',
      header: 'Acciones',
      cell: (study) => (
        <Button
          variant="secondary"
          disabled={assignment.isPending}
          onClick={() => selectStudy(study)}
        >
          Tomar estudio
        </Button>
      ),
    },
  ]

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

      queryClient.setQueryData<AvailableStudy[]>(AVAILABLE_STUDIES_KEY, (current) =>
        current?.filter((study) => study.id !== analysis.study_id),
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
              availableStudies.isFetching || assignedAnalyses.isFetching || assignment.isPending
            }
            onClick={refreshStudies}
          >
            Actualizar
          </Button>
        }
      />

      {error && <Alert kind="error">{error}</Alert>}

      {success && <Alert kind="success">{success}</Alert>}

      {hasRequestedStudy && (
        <Card className="space-y-3">
          {isValidRequestedStudy ? (
            <p className="text-sm font-medium">Mostrando el estudio #{requestedStudyId}.</p>
          ) : (
            <Alert kind="warning">El identificador del estudio no es válido.</Alert>
          )}

          {requestedStudyNotFound && (
            <Alert kind="warning">
              El estudio solicitado ya no se encuentra disponible ni está asignado a tu cuenta.
            </Alert>
          )}

          <Button variant="secondary" disabled={assignment.isPending} onClick={clearStudyFilter}>
            Ver todos los estudios
          </Button>
        </Card>
      )}

      <Card className="space-y-4">
        <h2 className="text-lg font-semibold text-ink">Estudios pendientes de asignación</h2>

        {availableStudies.isPending ? (
          <LoadingRows rows={3} label="Cargando estudios disponibles..." />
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
          <DataTable
            caption="Estudios pendientes de asignación"
            columns={availableColumns}
            rows={visibleAvailableStudies}
            getRowId={(study) => study.id}
            defaultDensity="compact"
          />
        )}
      </Card>

      <Card className="space-y-4">
        <h2 className="text-lg font-semibold text-ink">Mis estudios asignados</h2>

        {assignedAnalyses.isPending ? (
          <LoadingRows rows={3} label="Cargando estudios asignados..." />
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
            <DataTable
              caption="Mis estudios asignados"
              columns={ASSIGNED_COLUMNS}
              rows={visibleAssignedAnalyses}
              getRowId={(analysis) => analysis.id}
              defaultDensity="compact"
            />

            <p className="text-sm text-muted">
              Ingresá a la sección de análisis para continuar trabajando sobre tus estudios
              asignados.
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

            <Button loading={assignment.isPending} onClick={confirmAssignment}>
              Confirmar asignación
            </Button>
          </>
        }
      >
        {selectedStudy && (
          <div className="space-y-4">
            <p>
              ¿Confirmás que querés tomar el estudio <strong>#{selectedStudy.id}</strong>?
            </p>

            {selectedStudy.pompe_urgent && (
              <Alert kind="warning">
                Este estudio tiene prioridad por sospecha urgente de enfermedad de Pompe.
              </Alert>
            )}

            <div className="rounded-control bg-panel-2 p-4">
              <p className="mb-2 font-medium">Genes solicitados</p>

              {selectedStudy.genes.length === 0 ? (
                <p className="text-sm text-muted">No hay genes registrados.</p>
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
              El estudio quedará asignado a tu cuenta y dejará de estar disponible para los demás
              bioinformáticos.
            </p>
          </div>
        )}
      </Modal>
    </section>
  )
}
