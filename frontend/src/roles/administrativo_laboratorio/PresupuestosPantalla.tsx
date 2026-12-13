import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api, errorMessage } from '../../lib/api'
import { Alert } from '../../components/Alert'
import { useToast } from '../../components/toast-context'
import { EmptyState } from '../../components/EmptyState'
import { DataTable } from '../../components/ui'
import { LoadingRows } from '../../components/Skeleton'
import { PageHeader } from '../../components/PageHeader'
import { Button } from '../../components/Button'

interface EstudioPendiente {
  id: number
  paciente: string
  cantidad_genes: number
}

interface DetalleEstudio {
  id: number
  paciente: string
  genes: string[]
  cantidad_genes: number
  importe_usd: number
  presupuesto_emitido: boolean
}

const RAIZ = '/presupuesto_pago'

export default function PresupuestosPantalla() {
  const queryClient = useQueryClient()
  const { notify } = useToast()
  const [seleccionado, setSeleccionado] = useState<number | null>(null)

  const bandeja = useQuery({
    queryKey: ['presupuestos', 'pendientes'],
    queryFn: () => api<EstudioPendiente[]>(`${RAIZ}/estudios-pendientes`),
  })

  const detalle = useQuery({
    queryKey: ['presupuestos', 'detalle', seleccionado],
    queryFn: () => api<DetalleEstudio>(`${RAIZ}/estudios/${seleccionado}`),
    enabled: seleccionado !== null,
  })

  const emitir = useMutation({
    mutationFn: (id: number) => api(`${RAIZ}/estudios/${id}/presupuesto`, { method: 'POST' }),
    onSuccess: () => {
      notify('Presupuesto emitido. El paciente recibió un aviso.')
      setSeleccionado(null)
      return queryClient.invalidateQueries({ queryKey: ['presupuestos'] })
    },
  })

  return (
    <section>
      <PageHeader title="Emitir el presupuesto" reference="Escenario 11 · M4-RF1" />

      {emitir.isError && (
        <Alert kind="error" className="mt-4">
          {errorMessage(emitir.error)}
        </Alert>
      )}

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <div>
          <h2 className="font-medium text-ink">Estudios sin presupuesto</h2>
          <div className="mt-2">
            <DataTable
              caption="Estudios sin presupuesto"
              columns={[
                {
                  id: 'estudio',
                  header: 'Estudio',
                  primary: true,
                  cell: (estudio) => (
                    <button
                      type="button"
                      aria-pressed={seleccionado === estudio.id}
                      onClick={() => {
                        emitir.reset()
                        setSeleccionado(estudio.id)
                      }}
                      className="rounded-control text-left font-medium text-ink underline-offset-2 hover:underline"
                    >
                      Estudio {estudio.id} · {estudio.paciente}
                    </button>
                  ),
                  sortValue: (estudio) => estudio.id,
                },
                {
                  id: 'genes',
                  header: 'Genes',
                  align: 'end',
                  cell: (estudio) => `${estudio.cantidad_genes} genes`,
                  sortValue: (estudio) => estudio.cantidad_genes,
                },
              ]}
              rows={bandeja.data ?? []}
              getRowId={(estudio) => estudio.id}
              activeRowId={seleccionado}
              onRowClick={(estudio) => {
                emitir.reset()
                setSeleccionado(estudio.id)
              }}
              defaultDensity="compact"
              loading={bandeja.isPending}
              error={
                bandeja.isError
                  ? `No se pudo cargar la bandeja: ${errorMessage(bandeja.error)}`
                  : null
              }
              onRetry={() => void bandeja.refetch()}
              empty={<EmptyState>No hay estudios sin presupuesto.</EmptyState>}
            />
          </div>
        </div>

        {seleccionado !== null && (
          <div>
            <h2 className="font-medium text-ink">Detalle del estudio</h2>
            {detalle.isPending && <LoadingRows rows={3} label="Cargando…" />}
            {detalle.isError && (
              <Alert kind="error" className="mt-2">
                No se pudo cargar el estudio: {errorMessage(detalle.error)}
              </Alert>
            )}
            {detalle.data && (
              <div className="mt-2 rounded-card border border-hair bg-panel shadow-card p-4 text-sm">
                <p>
                  Paciente: <strong>{detalle.data.paciente}</strong>
                </p>
                <p className="mt-3 text-muted">Genes ({detalle.data.cantidad_genes})</p>
                <ul className="mt-1 flex flex-wrap gap-2">
                  {detalle.data.genes.map((gen) => (
                    <li key={gen} className="rounded bg-panel-2 px-2 py-0.5">
                      {gen}
                    </li>
                  ))}
                </ul>
                <p className="mt-4 text-lg font-semibold text-ink">
                  Importe: USD {detalle.data.importe_usd}
                </p>
                <p className="text-muted">Incluye la extracción y el turno.</p>
                <Button
                  onClick={() => emitir.mutate(detalle.data.id)}
                  disabled={emitir.isPending}

                  className="mt-4"
                >
                  Emitir presupuesto
                </Button>
              </div>
            )}
          </div>
        )}
      </div>
    </section>
  )
}
