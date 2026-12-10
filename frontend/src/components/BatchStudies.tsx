import { useEffect, useState } from 'react'
import { Alert } from './Alert'
import { Button } from './Button'
import { LoadingRows } from './Skeleton'
import { DataTable, StatusBadge, type Column } from './ui'
import { getBatchStudies, logisticsErrorMessage, type BatchStudy } from '../lib/logistics'

interface BatchStudiesProps {
  batchId: number
}

const COLUMNS: Column<BatchStudy>[] = [
  {
    id: 'estudio',
    header: 'Estudio',
    cell: (study) => `#${study.id}`,
    sortValue: (study) => study.id,
    primary: true,
  },
  {
    id: 'estado',
    header: 'Estado',
    cell: (study) => <StatusBadge kind="estudio" status={study.state} />,
  },
  {
    id: 'prioridad',
    header: 'Prioridad',
    cell: (study) =>
      study.pompe_urgent ? (
        <span className="font-semibold text-warn">Pompe urgente</span>
      ) : (
        <span className="text-muted">Normal</span>
      ),
    sortValue: (study) => (study.pompe_urgent ? 0 : 1),
  },
]

export function BatchStudies({ batchId }: BatchStudiesProps) {
  const [refreshVersion, setRefreshVersion] = useState(0)

  const [requestResult, setRequestResult] = useState<{
    batchId: number
    refreshVersion: number
    studies: BatchStudy[]
    error: string
  } | null>(null)

  const isCurrentResult =
    requestResult !== null &&
    requestResult.batchId === batchId &&
    requestResult.refreshVersion === refreshVersion

  const isLoading = !isCurrentResult
  const studies = isCurrentResult ? requestResult.studies : []
  const error = isCurrentResult ? requestResult.error : ''

  useEffect(() => {
    const controller = new AbortController()
    let isActive = true

    getBatchStudies(batchId, controller.signal)
      .then((result) => {
        if (isActive) {
          setRequestResult({
            batchId,
            refreshVersion,
            studies: result,
            error: '',
          })
        }
      })
      .catch((requestError: unknown) => {
        if (isActive) {
          setRequestResult({
            batchId,
            refreshVersion,
            studies: [],
            error: logisticsErrorMessage(requestError),
          })
        }
      })

    return () => {
      isActive = false
      controller.abort()
    }
  }, [batchId, refreshVersion])

  if (isLoading) {
    return <LoadingRows rows={3} label="Cargando estudios del lote..." />
  }

  if (error) {
    return (
      <div className="space-y-3">
        <Alert kind="error">{error}</Alert>

        <Button variant="secondary" onClick={() => setRefreshVersion((version) => version + 1)}>
          Reintentar
        </Button>
      </div>
    )
  }

  if (studies.length === 0) {
    return <Alert kind="info">Este lote no tiene estudios asignados.</Alert>
  }

  return (
    <div className="space-y-3">
      <p className="text-sm text-muted">Estudios asignados: {studies.length}</p>

      <DataTable
        caption="Estudios del lote"
        columns={COLUMNS}
        rows={studies}
        getRowId={(study) => study.id}
        defaultDensity="compact"
        maxHeightClass="max-h-80"
      />
    </div>
  )
}
