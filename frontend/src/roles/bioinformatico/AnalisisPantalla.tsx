import { useRef, useState } from 'react'
import {
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query'

import { errorMessage } from '../../lib/api'

import {
  listAssignedAnalyses,
  getAnalysis,
  downloadRawData,
  getVariantCatalog,
  registerVariant,
  removeVariant,
  completeAnalysis,
  type AnalysisOutcome,
  type AnalysisVariant,
} from '../../lib/bioinformatics'

import { Alert } from '../../components/Alert'
import { Button } from '../../components/Button'
import { Modal } from '../../components/Modal'
import { Card } from '../../components/Card'
import { EmptyState } from '../../components/EmptyState'
import { ErrorState } from '../../components/ErrorState'
import { LoadingRows } from '../../components/Skeleton'
import { PageHeader } from '../../components/PageHeader'
import { FIELD_CLASS } from '../../components/TextField'
import { TD_CLASS, TH_CLASS } from '../../components/Table'

const ASSIGNED_ANALYSES_KEY = [
  'bioinformatics',
  'assigned-analyses',
]

const PAGE_SIZE = 50

const OUTCOME_LABELS: Record<AnalysisOutcome, string> = {
  Negativo: 'Negativo',
  ConVariantes: 'Con variantes',
  ADNInsuficiente: 'ADN insuficiente',
}

function formatDate(value: string): string {
  return new Date(value).toLocaleString('es-AR')
}

function classificationLabel(value: string): string {
  if (value === 'VUS') {
    return 'Variante de significado incierto (VUS)'
  }

  return value
}

export default function AnalisisPantalla() {
  const queryClient = useQueryClient()
  const operationLock = useRef(false)

  const [analysisId, setAnalysisId] = useState<number | null>(null)

  const [gene, setGene] = useState('')
  const [searchInput, setSearchInput] = useState('')
  const [search, setSearch] = useState('')
  const [offset, setOffset] = useState(0)

  const [selectedVariant, setSelectedVariant] = useState('')
  const [copies, setCopies] = useState(1)

  const [pendingRemoval, setPendingRemoval] =
    useState<AnalysisVariant | null>(null)

  const [pendingOutcome, setPendingOutcome] =
    useState<AnalysisOutcome | null>(null)

  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  const assignedAnalyses = useQuery({
    queryKey: ASSIGNED_ANALYSES_KEY,
    queryFn: listAssignedAnalyses,
    retry: false,
  })

  const analysis = useQuery({
    queryKey: ['bioinformatics', 'analysis', analysisId],
    queryFn: () => getAnalysis(analysisId!),
    enabled: analysisId !== null,
    retry: false,
  })

  const detail = analysis.data

  const catalog = useQuery({
    queryKey: [
      'bioinformatics',
      'variant-catalog',
      analysisId,
      gene,
      search,
      offset,
    ],

    queryFn: () =>
      getVariantCatalog(
        analysisId!,
        gene,
        search,
        offset,
        PAGE_SIZE,
      ),

    enabled:
      analysisId !== null &&
      Boolean(gene) &&
      Boolean(detail) &&
      !detail?.finished_at,

    retry: false,
  })

  const selectedCatalogVariant = catalog.data?.items.find(
    (item) => item.variant === selectedVariant,
  )

  const download = useMutation({
    mutationFn: ({
      id,
      studyId,
    }: {
      id: number
      studyId: number
    }) => downloadRawData(id, studyId),

    onSuccess: () => {
      setSuccess('Los datos crudos se descargaron correctamente.')
    },

    onError: (caughtError) => {
      setError(errorMessage(caughtError))
    },

    onSettled: releaseLock,
  })

  const registration = useMutation({
    mutationFn: ({
      id,
      selectedGene,
      variant,
      variantCopies,
    }: {
      id: number
      selectedGene: string
      variant: string
      variantCopies: number
    }) =>
      registerVariant(
        id,
        selectedGene,
        variant,
        variantCopies,
      ),

    onSuccess: async (variant) => {
      setSelectedVariant('')
      setCopies(1)

      setSuccess(
        `La variante ${variant.variant} se registró correctamente.`,
      )

      await queryClient.invalidateQueries({
        queryKey: [
          'bioinformatics',
          'analysis',
          variant.analysis_id,
        ],
      })
    },

    onError: async (caughtError) => {
      setError(errorMessage(caughtError))
      await refreshAnalysis()
    },

    onSettled: releaseLock,
  })

  const removal = useMutation({
    mutationFn: ({
      id,
      variantId,
    }: {
      id: number
      variantId: number
    }) => removeVariant(id, variantId),

    onSuccess: async () => {
      setPendingRemoval(null)
      setSuccess('La variante se eliminó correctamente.')

      await refreshAnalysis()
    },

    onError: async (caughtError) => {
      setPendingRemoval(null)
      setError(errorMessage(caughtError))

      await refreshAnalysis()
    },

    onSettled: releaseLock,
  })

  const completion = useMutation({
    mutationFn: ({
      id,
      outcome,
    }: {
      id: number
      outcome: AnalysisOutcome
    }) => completeAnalysis(id, outcome),

    onSuccess: async (result) => {
      setPendingOutcome(null)
      setAnalysisId(null)
      resetCatalog()

      if (result.outcome === 'ADNInsuficiente') {
        setSuccess(
          `El análisis del estudio #${result.study_id} ` +
            'finalizó por ADN insuficiente. ' +
            'Se registró la solicitud de remuestreo.',
        )
      } else {
        setSuccess(
          `El análisis del estudio #${result.study_id} ` +
            'finalizó correctamente. El informe se encuentra ' +
            'disponible para el médico y el paciente.',
        )
      }

      await queryClient.invalidateQueries({
        queryKey: ['bioinformatics'],
      })

      await queryClient.invalidateQueries({
        queryKey: ['studies'],
      })
    },

    onError: async (caughtError) => {
      setPendingOutcome(null)
      setError(errorMessage(caughtError))

      await queryClient.invalidateQueries({
        queryKey: ['bioinformatics'],
      })
    },

    onSettled: releaseLock,
  })

  const busy =
    download.isPending ||
    registration.isPending ||
    removal.isPending ||
    completion.isPending

  const isClosed = Boolean(detail?.finished_at)

  function releaseLock() {
    operationLock.current = false
  }

  function acquireLock(): boolean {
    if (operationLock.current) {
      return false
    }

    operationLock.current = true

    setError('')
    setSuccess('')

    return true
  }

  async function refreshAnalysis() {
    if (analysisId === null) return

    await queryClient.invalidateQueries({
      queryKey: ['bioinformatics', 'analysis', analysisId],
    })
  }

  function resetCatalog() {
    setGene('')
    setSearchInput('')
    setSearch('')
    setOffset(0)
    setSelectedVariant('')
    setCopies(1)
  }

  function selectAnalysis(value: string) {
    if (busy) return

    setAnalysisId(value ? Number(value) : null)

    resetCatalog()

    setPendingRemoval(null)
    setPendingOutcome(null)
    setError('')
    setSuccess('')
  }

  function selectGene(value: string) {
    setGene(value)
    setSearchInput('')
    setSearch('')
    setOffset(0)
    setSelectedVariant('')
    setCopies(1)
  }

  function searchVariants() {
    setSelectedVariant('')
    setOffset(0)
    setSearch(searchInput.trim())
  }

  function changePage(value: number) {
    setSelectedVariant('')
    setOffset(Math.max(0, value))
  }

  function handleDownload() {
    if (
      !detail ||
      !detail.has_raw_data ||
      isClosed ||
      !acquireLock()
    ) {
      return
    }

    download.mutate({
      id: detail.id,
      studyId: detail.study_id,
    })
  }

  function handleRegistration() {
    if (
      !detail ||
      !gene ||
      !selectedCatalogVariant ||
      isClosed ||
      !acquireLock()
    ) {
      return
    }

    registration.mutate({
      id: detail.id,
      selectedGene: gene,
      variant: selectedCatalogVariant.variant,
      variantCopies: copies,
    })
  }

  function confirmRemoval() {
    if (
      !detail ||
      !pendingRemoval ||
      isClosed ||
      !acquireLock()
    ) {
      return
    }

    removal.mutate({
      id: detail.id,
      variantId: pendingRemoval.id,
    })
  }

  function confirmCompletion() {
    if (
      !detail ||
      !pendingOutcome ||
      isClosed ||
      !acquireLock()
    ) {
      return
    }

    completion.mutate({
      id: detail.id,
      outcome: pendingOutcome,
    })
  }

  function refreshScreen() {
    void assignedAnalyses.refetch()

    if (analysisId !== null) {
      void analysis.refetch()
    }

    if (gene && !isClosed) {
      void catalog.refetch()
    }
  }

  return (
    <section className="space-y-6">
      <PageHeader
        title="Análisis de estudios"
        description="Consultá tus estudios asignados, analizá los datos crudos y registrá los resultados."
        actions={
          <Button
            variant="secondary"
            disabled={
              busy ||
              assignedAnalyses.isFetching ||
              analysis.isFetching
            }
            onClick={refreshScreen}
          >
            Actualizar
          </Button>
        }
      />

      {error && <Alert kind="error">{error}</Alert>}

      {success && <Alert kind="success">{success}</Alert>}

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
        ) : assignedAnalyses.data.length === 0 ? (
          <EmptyState>
            No tenés estudios pendientes de análisis.
          </EmptyState>
        ) : (
          <div>
            <label
              htmlFor="analysis-study"
              className="block text-sm font-medium"
            >
              Seleccioná un estudio
            </label>

            <select
              id="analysis-study"
              className={FIELD_CLASS}
              value={analysisId ?? ''}
              disabled={busy}
              onChange={(event) =>
                selectAnalysis(event.target.value)
              }
            >
              <option value="">
                Seleccioná un estudio asignado
              </option>

              {assignedAnalyses.data.map((item) => (
                <option key={item.id} value={item.id}>
                  Estudio #{item.study_id} — Análisis #{item.id}
                </option>
              ))}
            </select>
          </div>
        )}
      </Card>

      {analysisId !== null && analysis.isPending && (
        <LoadingRows
          rows={4}
          label="Cargando información del análisis..."
        />
      )}

      {analysisId !== null && analysis.isError && (
        <ErrorState
          retrying={analysis.isFetching}
          onRetry={() => void analysis.refetch()}
        >
          {errorMessage(analysis.error)}
        </ErrorState>
      )}

      {detail && !analysis.isError && (
        <>
          <Card className="space-y-4">
            <h2 className="text-lg font-semibold text-ink">
              Estudio #{detail.study_id}
            </h2>

            <div className="grid gap-4 text-sm sm:grid-cols-2">
              <p>
                <strong>Análisis:</strong> #{detail.id}
              </p>

              <p>
                <strong>Asignado el:</strong>{' '}
                {formatDate(detail.started_at)}
              </p>

              <p>
                <strong>Estado:</strong>{' '}
                {isClosed ? 'Finalizado' : 'En análisis'}
              </p>

              <p>
                <strong>Datos crudos:</strong>{' '}
                {detail.has_raw_data
                  ? 'Disponibles'
                  : 'No disponibles'}
              </p>
            </div>

            {isClosed && (
              <Alert kind="warning">
                Este análisis ya está finalizado y no admite
                modificaciones.
              </Alert>
            )}

            <Button
              variant="secondary"
              loading={download.isPending}
              disabled={
                busy ||
                isClosed ||
                !detail.has_raw_data
              }
              onClick={handleDownload}
            >
              Descargar datos crudos
            </Button>
          </Card>

          <Card className="space-y-4">
            <h2 className="text-lg font-semibold text-ink">
              Genes solicitados
            </h2>

            {detail.genes.length === 0 ? (
              <EmptyState>
                No hay genes registrados para este estudio.
              </EmptyState>
            ) : (
              <div className="flex flex-wrap gap-2">
                {detail.genes.map((item) => (
                  <span
                    key={item.gene}
                    className="rounded-control bg-panel-2 px-3 py-2 text-sm font-medium"
                  >
                    {item.gene}
                  </span>
                ))}
              </div>
            )}
          </Card>

          {!isClosed && (
            <Card className="space-y-5">
              <h2 className="text-lg font-semibold text-ink">
                Registrar variante
              </h2>

              <p className="text-sm text-muted">
                Seleccioná un gen y consultá las variantes
                disponibles en el catálogo de APIGen.
              </p>

              <div>
                <label
                  htmlFor="variant-gene"
                  className="block text-sm font-medium"
                >
                  Gen
                </label>

                <select
                  id="variant-gene"
                  className={FIELD_CLASS}
                  value={gene}
                  disabled={busy}
                  onChange={(event) =>
                    selectGene(event.target.value)
                  }
                >
                  <option value="">Seleccioná un gen</option>

                  {detail.genes.map((item) => (
                    <option
                      key={item.gene}
                      value={item.gene}
                    >
                      {item.gene}
                    </option>
                  ))}
                </select>
              </div>

              {gene && (
                <>
                  <form
                    className="flex flex-wrap items-end gap-3"
                    onSubmit={(event) => {
                      event.preventDefault()
                      searchVariants()
                    }}
                  >
                    <div className="min-w-0 flex-1">
                      <label
                        htmlFor="variant-search"
                        className="block text-sm font-medium"
                      >
                        Buscar variante
                      </label>

                      <input
                        id="variant-search"
                        className={FIELD_CLASS}
                        value={searchInput}
                        maxLength={200}
                        disabled={busy}
                        placeholder="Ingresá una nomenclatura HGVS"
                        onChange={(event) =>
                          setSearchInput(event.target.value)
                        }
                      />
                    </div>

                    <Button
                      type="submit"
                      variant="secondary"
                      disabled={busy || catalog.isFetching}
                    >
                      Buscar
                    </Button>
                  </form>

                  {catalog.isPending ? (
                    <LoadingRows
                      rows={3}
                      label="Consultando variantes en APIGen..."
                    />
                  ) : catalog.isError ? (
                    <ErrorState
                      retrying={catalog.isFetching}
                      onRetry={() => void catalog.refetch()}
                    >
                      {errorMessage(catalog.error)}
                    </ErrorState>
                  ) : catalog.data.items.length === 0 ? (
                    <EmptyState>
                      No se encontraron variantes para la
                      búsqueda realizada.
                    </EmptyState>
                  ) : (
                    <>
                      <div>
                        <label
                          htmlFor="catalog-variant"
                          className="block text-sm font-medium"
                        >
                          Variante
                        </label>

                        <select
                          id="catalog-variant"
                          className={FIELD_CLASS}
                          value={selectedVariant}
                          disabled={busy}
                          onChange={(event) =>
                            setSelectedVariant(event.target.value)
                          }
                        >
                          <option value="">
                            Seleccioná una variante
                          </option>

                          {catalog.data.items.map((item) => (
                            <option
                              key={item.variant}
                              value={item.variant}
                            >
                              {item.hgvs_c} —{' '}
                              {classificationLabel(
                                item.classification,
                              )}
                            </option>
                          ))}
                        </select>
                      </div>

                      <div className="flex flex-wrap items-center justify-between gap-3">
                        <p className="text-sm text-muted">
                          Mostrando{' '}
                          {catalog.data.offset + 1} a{' '}
                          {catalog.data.offset +
                            catalog.data.items.length}{' '}
                          de {catalog.data.total} variantes.
                        </p>

                        <div className="flex gap-2">
                          <Button
                            variant="secondary"
                            disabled={
                              busy ||
                              catalog.isFetching ||
                              offset === 0
                            }
                            onClick={() =>
                              changePage(offset - PAGE_SIZE)
                            }
                          >
                            Anterior
                          </Button>

                          <Button
                            variant="secondary"
                            disabled={
                              busy ||
                              catalog.isFetching ||
                              offset + PAGE_SIZE >=
                                catalog.data.total
                            }
                            onClick={() =>
                              changePage(offset + PAGE_SIZE)
                            }
                          >
                            Siguiente
                          </Button>
                        </div>
                      </div>
                    </>
                  )}

                  {selectedCatalogVariant && (
                    <>
                      <div className="space-y-2 rounded-control bg-panel-2 p-4 text-sm">
                        <p>
                          <strong>Gen:</strong>{' '}
                          {selectedCatalogVariant.gene}
                        </p>

                        <p>
                          <strong>Variante:</strong>{' '}
                          {selectedCatalogVariant.hgvs_c}
                        </p>

                        <p>
                          <strong>Proteína:</strong>{' '}
                          {selectedCatalogVariant.protein ||
                            'No informada'}
                        </p>

                        <p>
                          <strong>Clasificación:</strong>{' '}
                          {classificationLabel(
                            selectedCatalogVariant.classification,
                          )}
                        </p>
                      </div>

                      <div>
                        <label
                          htmlFor="variant-copies"
                          className="block text-sm font-medium"
                        >
                          Cantidad de copias
                        </label>

                        <select
                          id="variant-copies"
                          className={FIELD_CLASS}
                          value={copies}
                          disabled={busy}
                          onChange={(event) =>
                            setCopies(Number(event.target.value))
                          }
                        >
                          <option value={1}>Una copia</option>
                          <option value={2}>Dos copias</option>
                        </select>
                      </div>

                      <Button
                        loading={registration.isPending}
                        disabled={
                          busy ||
                          !detail.has_raw_data ||
                          catalog.isFetching
                        }
                        onClick={handleRegistration}
                      >
                        Registrar variante
                      </Button>
                    </>
                  )}
                </>
              )}
            </Card>
          )}

          <Card className="space-y-4">
            <h2 className="text-lg font-semibold text-ink">
              Variantes registradas ({detail.variants.length})
            </h2>

            {detail.variants.length === 0 ? (
              <EmptyState>
                Todavía no se registraron variantes.
              </EmptyState>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr>
                      <th className={TH_CLASS}>Gen</th>
                      <th className={TH_CLASS}>Variante</th>
                      <th className={TH_CLASS}>
                        Clasificación
                      </th>
                      <th className={TH_CLASS}>Copias</th>

                      {!isClosed && (
                        <th className={TH_CLASS}>Acciones</th>
                      )}
                    </tr>
                  </thead>

                  <tbody>
                    {detail.variants.map((item) => (
                      <tr key={item.id}>
                        <td className={TD_CLASS}>
                          {item.gene}
                        </td>

                        <td className={TD_CLASS}>
                          {item.variant}
                        </td>

                        <td className={TD_CLASS}>
                          {classificationLabel(
                            item.classification,
                          )}
                        </td>

                        <td className={TD_CLASS}>
                          {item.copies}
                        </td>

                        {!isClosed && (
                          <td className={TD_CLASS}>
                            <Button
                              variant="secondary"
                              disabled={busy}
                              onClick={() =>
                                setPendingRemoval(item)
                              }
                            >
                              Eliminar
                            </Button>
                          </td>
                        )}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>

          {!isClosed && (
            <Card className="space-y-4">
              <h2 className="text-lg font-semibold text-ink">
                Finalizar análisis
              </h2>

              <p className="text-sm text-muted">
                Verificá las variantes registradas antes de
                confirmar el resultado. Una vez finalizado,
                el análisis no podrá modificarse.
              </p>

              <div className="flex flex-wrap gap-3">
                <Button
                  disabled={
                    busy ||
                    !detail.has_raw_data ||
                    analysis.isFetching
                  }
                  onClick={() =>
                    setPendingOutcome(
                      detail.variants.length > 0
                        ? 'ConVariantes'
                        : 'Negativo',
                    )
                  }
                >
                  {detail.variants.length > 0
                    ? 'Finalizar con variantes'
                    : 'Finalizar como negativo'}
                </Button>

                <Button
                  variant="secondary"
                  disabled={
                    busy ||
                    !detail.has_raw_data ||
                    analysis.isFetching
                  }
                  onClick={() =>
                    setPendingOutcome('ADNInsuficiente')
                  }
                >
                  Informar ADN insuficiente
                </Button>
              </div>
            </Card>
          )}
        </>
      )}

      <Modal
        open={pendingRemoval !== null}
        title="Eliminar variante"
        dismissible={!busy}
        onClose={() => setPendingRemoval(null)}
        actions={
          <>
            <Button
              variant="secondary"
              disabled={busy}
              onClick={() => setPendingRemoval(null)}
            >
              Cancelar
            </Button>

            <Button
              loading={removal.isPending}
              onClick={confirmRemoval}
            >
              Confirmar eliminación
            </Button>
          </>
        }
      >
        {pendingRemoval && (
          <p>
            ¿Confirmás que querés eliminar la variante{' '}
            <strong>{pendingRemoval.variant}</strong> del
            análisis?
          </p>
        )}
      </Modal>

      <Modal
        open={pendingOutcome !== null}
        title="Confirmar finalización del análisis"
        dismissible={!busy}
        onClose={() => setPendingOutcome(null)}
        actions={
          <>
            <Button
              variant="secondary"
              disabled={busy}
              onClick={() => setPendingOutcome(null)}
            >
              Cancelar
            </Button>

            <Button
              loading={completion.isPending}
              onClick={confirmCompletion}
            >
              Confirmar finalización
            </Button>
          </>
        }
      >
        {detail && pendingOutcome && (
          <div className="space-y-4">
            <p>
              <strong>Estudio:</strong> #{detail.study_id}
            </p>

            <p>
              <strong>Resultado:</strong>{' '}
              {OUTCOME_LABELS[pendingOutcome]}
            </p>

            <p>
              <strong>Variantes registradas:</strong>{' '}
              {detail.variants.length}
            </p>

            {pendingOutcome === 'ADNInsuficiente' ? (
              <Alert kind="warning">
                Se finalizará el análisis por ADN insuficiente
                y se solicitará un remuestreo. No se generará
                un informe de resultados.
              </Alert>
            ) : (
              <p>
                Se generará el informe de resultados y quedará
                disponible para el médico tratante y el paciente.
              </p>
            )}

            <p className="font-medium">
              Esta operación no podrá deshacerse.
            </p>
          </div>
        )}
      </Modal>
    </section>
  )
}