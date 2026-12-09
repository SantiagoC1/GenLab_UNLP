import { useEffect, useState } from 'react'
import { Alert } from './Alert'
import { Button } from './Button'
import { LoadingRows } from './Skeleton'
import { StatusBadge } from './ui'
import { getBatchStudies, logisticsErrorMessage, type BatchStudy } from '../lib/logistics'

interface BatchStudiesProps {
  batchId: number
}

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

      <div className="overflow-x-auto rounded-lg border border-line">
        <table className="w-full text-left text-sm">
          <thead className="bg-panel-2">
            <tr>
              <th scope="col" className="p-3">
                Estudio
              </th>

              <th scope="col" className="p-3">
                Estado
              </th>

              <th scope="col" className="p-3">
                Prioridad
              </th>
            </tr>
          </thead>

          <tbody>
            {studies.map((study) => (
              <tr key={study.id} className="border-t border-line">
                <td className="p-3 font-medium">#{study.id}</td>

                <td className="p-3">
                  <StatusBadge kind="estudio" status={study.state} />
                </td>

                <td className="p-3">
                  {study.pompe_urgent ? (
                    <span className="font-semibold text-warn">Pompe urgente</span>
                  ) : (
                    <span className="text-muted">Normal</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
