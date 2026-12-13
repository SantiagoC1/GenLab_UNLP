import { useState } from 'react'
import { downloadFile } from '../lib/download'
import { rutaDelComprobante, useMisComprobantes } from '../lib/facturacion'
import { errorMessage } from '../lib/api'
import { Button } from './Button'
import { ErrorState } from './ErrorState'
import { StatusBadge } from './ui'

/**
 * "Descargar comprobante" de un estudio, solo cuando existe. Si todavía está pendiente muestra
 * el estado en vez del botón; si la lista falla, un error con reintento. Sin comprobante no
 * muestra nada: un estudio sin pagar no tiene por qué mostrar un estado vacío.
 */
export function ComprobanteButton({ estudioId }: { estudioId: number }) {
  const comprobantes = useMisComprobantes()
  const [error, setError] = useState<string | null>(null)
  const [descargando, setDescargando] = useState(false)

  if (comprobantes.isError) {
    return (
      <ErrorState onRetry={() => void comprobantes.refetch()} retrying={comprobantes.isFetching}>
        No pudimos consultar tu comprobante. {errorMessage(comprobantes.error)}
      </ErrorState>
    )
  }
  const comprobante = comprobantes.data?.find((c) => c.estudio_id === estudioId)
  if (!comprobante) return null
  if (comprobante.estado === 'Pendiente') {
    return <StatusBadge kind="comprobante" status="Pendiente" />
  }

  const descargar = async () => {
    setError(null)
    setDescargando(true)
    try {
      await downloadFile(rutaDelComprobante(estudioId), `comprobante-estudio-${estudioId}.pdf`)
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setDescargando(false)
    }
  }

  return (
    <div className="flex flex-wrap items-center gap-2">
      <Button variant="secondary" onClick={() => void descargar()} loading={descargando}>
        Descargar comprobante
      </Button>
      {error && (
        <ErrorState onRetry={() => void descargar()} retrying={descargando}>
          {error}
        </ErrorState>
      )}
    </div>
  )
}
