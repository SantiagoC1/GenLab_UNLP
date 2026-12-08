import { useEffect, useState } from 'react'
import { Alert } from './Alert'
import { Button } from './Button'
import { LoadingRows } from './Skeleton'
import {
  getBatchStudies,
  logisticsErrorMessage,
  type BatchStudy,
} from '../lib/logistics'

interface BatchStudiesProps {
  batchId: number
}

export function BatchStudies({
  batchId,
}: BatchStudiesProps) {
  const [studies, setStudies] = useState<BatchStudy[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState('')
  const [refreshVersion, setRefreshVersion] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    let isActive = true

    setStudies([])
    setIsLoading(true)
    setError('')

    getBatchStudies(batchId, controller.signal)
      .then((result) => {
        if (isActive) {
          setStudies(result)
        }
      })
      .catch((requestError: unknown) => {
        if (isActive) {
          setError(logisticsErrorMessage(requestError))
        }
      })
      .finally(() => {
        if (isActive) {
          setIsLoading(false)
        }
      })

    return () => {
      isActive = false
      controller.abort()
    }
  }, [batchId, refreshVersion])

  if (isLoading) {
    return (
      <LoadingRows
        rows={3}
        label="Cargando estudios del lote..."
      />
    )
  }

  if (error) {
    return (
      <div className="space-y-3">
        <Alert kind="error">{error}</Alert>

        <Button
          variant="secondary"
          onClick={() =>
            setRefreshVersion((version) => version + 1)
          }
        >
          Reintentar
        </Button>
      </div>
    )
  }

  if (studies.length === 0) {
    return (
      <Alert kind="info">
        Este lote no tiene estudios asignados.
      </Alert>
    )
  }

  return (
    <div className="space-y-3">
      <p className="text-sm text-muted">
        Estudios asignados: {studies.length}
      </p>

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
              <tr
                key={study.id}
                className="border-t border-line"
              >
                <td className="p-3 font-medium">
                  #{study.id}
                </td>

                <td className="p-3">
                  {study.state.replace(
                    /([a-z])([A-Z])/g,
                    '$1 $2',
                  )}
                </td>

                <td className="p-3">
                  {study.pompe_urgent ? (
                    <span className="font-semibold text-warn">
                      Pompe urgente
                    </span>
                  ) : (
                    <span className="text-muted">
                      Normal
                    </span>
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