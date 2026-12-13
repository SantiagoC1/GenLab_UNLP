import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Alert } from '../../components/Alert'
import { ErrorState } from '../../components/ErrorState'
import { Button } from '../../components/Button'
import { api, errorMessage } from '../../lib/api'
import { downloadFile } from '../../lib/download'
import { MIS_TURNOS_KEY, formatearFechaHora, type Turno } from '../../lib/turnos'
import { PageContainer } from '../../components/PageContainer'
import { EmptyState, PageHeader, SkeletonRows } from '../../components/ui'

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
    <PageContainer>
      <PageHeader
        title="Orden de extracción y consentimiento informado"
        description="Descargá los documentos de tu turno vigente."
      />

      <div className="space-y-3">
        {turnos.isPending && <SkeletonRows rows={3} />}
        {turnos.isError && (
          <ErrorState onRetry={() => void turnos.refetch()} retrying={turnos.isFetching}>
            {errorMessage(turnos.error)}
          </ErrorState>
        )}
        {error && <Alert kind="error">{error}</Alert>}
      </div>

      {turnos.data && vigentes.length === 0 && (
        <EmptyState
          icon="file"
          title="No tenés un turno de extracción vigente"
          description="La orden y el consentimiento aparecen cuando sacás un turno."
          action={
            <Link
              to="/paciente/turno"
              className="press inline-flex min-h-11 items-center justify-center rounded-control border border-line bg-panel px-4 py-2 text-sm font-medium text-ink hover:bg-panel-2"
            >
              Sacar un turno
            </Link>
          }
        />
      )}

      <ul className="grid gap-4 md:grid-cols-2">
        {vigentes.map((turno) => (
          <li
            key={turno.id}
            className="rounded-card border border-hair bg-panel p-4 text-sm shadow-card"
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
    </PageContainer>
  )
}
