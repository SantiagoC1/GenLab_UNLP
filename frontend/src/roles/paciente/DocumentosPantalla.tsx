import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Alert } from '../../components/Alert'
import { ErrorState } from '../../components/ErrorState'
import { Button } from '../../components/Button'
import { api, errorMessage } from '../../lib/api'
import { downloadFile } from '../../lib/download'
import { MIS_TURNOS_KEY, formatearFechaHora, type Turno } from '../../lib/turnos'
import { LoadingRows } from '../../components/Skeleton'
import { PageHeader } from '../../components/PageHeader'

export default function DocumentosPantalla() {
  const [error, setError] = useState<string | null>(null)

  const turnos = useQuery({
    queryKey: MIS_TURNOS_KEY,
    queryFn: () => api<Turno[]>('/turnos/mis-turnos'),
  })
  const vigentes = (turnos.data ?? []).filter((t) => t.estado === 'Programado')

  function descargar(ruta: string | null, nombre: string) {
    if (!ruta) return
    setError(null)
    downloadFile(ruta, nombre).catch((e: unknown) => setError(errorMessage(e)))
  }

  return (
    <section>
      <PageHeader
        title="Orden de extracción y consentimiento informado"
        reference="Escenario 21 · M6-RF6"
      />

      <div className="mt-4 space-y-3">
        {turnos.isPending && <LoadingRows rows={3} label="Cargando…" />}
        {turnos.isError && (
          <ErrorState onRetry={() => void turnos.refetch()} retrying={turnos.isFetching}>
            {errorMessage(turnos.error)}
          </ErrorState>
        )}
        {error && <Alert kind="error">{error}</Alert>}
      </div>

      {turnos.data && vigentes.length === 0 && (
        <p className="mt-4 text-sm text-muted">
          No tenés un turno de extracción vigente.{' '}
          <Link to="../turno" className="font-medium text-brand underline">
            Sacar un turno
          </Link>
        </p>
      )}

      <ul className="mt-6 space-y-4">
        {vigentes.map((turno) => (
          <li
            key={turno.id}
            className="max-w-xl rounded-card border border-hair bg-panel shadow-card p-4 text-sm"
          >
            <p className="font-medium text-ink">Estudio {turno.estudio_id}</p>
            <p>{formatearFechaHora(turno.inicio)}</p>
            <p className="text-muted">
              {turno.laboratorio.nombre} · {turno.laboratorio.direccion}
            </p>
            <div className="mt-3 flex flex-wrap gap-3">
              <Button
                variant="secondary"
                onClick={() =>
                  descargar(turno.orden_extraccion_url, `orden-extraccion-${turno.id}.pdf`)
                }
              >
                Descargar la orden de extracción
              </Button>
              <Button
                variant="secondary"
                onClick={() => descargar(turno.consentimiento_url, 'consentimiento-informado.pdf')}
              >
                Descargar el consentimiento informado
              </Button>
            </div>
            <p className="mt-3 text-muted">
              Imprimí el consentimiento informado, completalo y firmalo (si sos menor de edad lo
              firman tus padres). Se entrega en papel en el laboratorio de extracción el día del
              turno: no se sube a la plataforma.
            </p>
          </li>
        ))}
      </ul>
    </section>
  )
}
