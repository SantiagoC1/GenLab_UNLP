import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../../lib/api'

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
      setSeleccionado(null)
      return queryClient.invalidateQueries({ queryKey: ['presupuestos'] })
    },
  })

  return (
    <section>
      <h1 className="text-xl font-semibold text-ink sm:text-2xl">Emitir el presupuesto</h1>
      <p className="mt-1 text-sm text-muted">Escenario 11 · M4-RF1</p>

      {emitir.isSuccess && (
        <p role="status" className="mt-4 rounded-lg bg-ok-soft p-3 text-sm text-ok">
          Presupuesto emitido. El paciente recibió un aviso.
        </p>
      )}
      {emitir.isError && (
        <p role="alert" className="mt-4 rounded-lg bg-error-soft p-3 text-sm text-error">
          {emitir.error.message}
        </p>
      )}

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <div>
          <h2 className="font-medium text-ink">Estudios sin presupuesto</h2>
          {bandeja.isPending && <p className="mt-2 text-sm text-muted">Cargando…</p>}
          {bandeja.isError && (
            <p role="alert" className="mt-2 text-sm text-error">
              No se pudo cargar la bandeja: {bandeja.error.message}
            </p>
          )}
          {bandeja.data?.length === 0 && (
            <p className="mt-2 text-sm text-muted">No hay estudios sin presupuesto.</p>
          )}
          <ul className="mt-2 divide-y divide-hair rounded-lg border border-hair">
            {bandeja.data?.map((estudio) => (
              <li key={estudio.id}>
                <button
                  type="button"
                  onClick={() => {
                    emitir.reset()
                    setSeleccionado(estudio.id)
                  }}
                  aria-pressed={seleccionado === estudio.id}
                  className="flex w-full justify-between gap-4 p-3 text-left text-sm hover:bg-panel-2 aria-pressed:bg-panel-2"
                >
                  <span>
                    Estudio {estudio.id} · {estudio.paciente}
                  </span>
                  <span className="text-muted">{estudio.cantidad_genes} genes</span>
                </button>
              </li>
            ))}
          </ul>
        </div>

        {seleccionado !== null && (
          <div>
            <h2 className="font-medium text-ink">Detalle del estudio</h2>
            {detalle.isPending && <p className="mt-2 text-sm text-muted">Cargando…</p>}
            {detalle.isError && (
              <p role="alert" className="mt-2 text-sm text-error">
                No se pudo cargar el estudio: {detalle.error.message}
              </p>
            )}
            {detalle.data && (
              <div className="mt-2 rounded-lg border border-hair p-4 text-sm">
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
                <button
                  type="button"
                  onClick={() => emitir.mutate(detalle.data.id)}
                  disabled={emitir.isPending}
                  className="mt-4 rounded-lg bg-ink px-4 py-2 text-white disabled:opacity-50"
                >
                  Emitir presupuesto
                </button>
              </div>
            )}
          </div>
        )}
      </div>
    </section>
  )
}
