import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Alert } from '../../components/Alert'
import { StatusBadge } from '../../components/ui'
import { Button } from '../../components/Button'
import { EmptyState } from '../../components/EmptyState'
import { ErrorState } from '../../components/ErrorState'
import { useToast } from '../../components/toast-context'
import { TextField } from '../../components/TextField'
import { api, json, errorMessage } from '../../lib/api'
import { CUPONES_KEY, type Cupon } from '../../lib/cupones'
import { downloadFile } from '../../lib/download'
import { LoadingRows } from '../../components/Skeleton'
import { PageHeader } from '../../components/PageHeader'

export default function GenerarCuponesPantalla() {
  const queryClient = useQueryClient()
  const { notify } = useToast()
  const [descuento, setDescuento] = useState('')
  const [cantidad, setCantidad] = useState('')
  const [errorPdf, setErrorPdf] = useState<string | null>(null)

  const cupones = useQuery({
    queryKey: CUPONES_KEY,
    queryFn: () => api<Cupon[]>('/cupones'),
  })

  const generar = useMutation({
    mutationFn: () =>
      api<Cupon[]>('/cupones/generar', {
        method: 'POST',
        ...json({ descuento: Number(descuento), cantidad: Number(cantidad) }),
      }),
    onSuccess: (generados) => {
      notify(
        `Se generaron ${generados.length} cupones Vigentes con el ${generados[0]?.descuento}% de descuento.`,
      )
      return queryClient.invalidateQueries({ queryKey: CUPONES_KEY })
    },
  })

  const descuentoValido = Number.isInteger(Number(descuento)) && Number(descuento) >= 1
  const cantidadValida = Number.isInteger(Number(cantidad)) && Number(cantidad) >= 1
  const puedeGenerar = descuentoValido && cantidadValida && Number(descuento) <= 100

  return (
    <section>
      <PageHeader title="Generar cupones de descuento" reference="Escenario 15 · M5-RF1, RF5" />

      <form
        className="mt-6 grid max-w-xl gap-4 sm:grid-cols-2"
        onSubmit={(event) => {
          event.preventDefault()
          if (puedeGenerar) generar.mutate()
        }}
      >
        <TextField
          label="Descuento (%)"
          type="number"
          min={1}
          max={100}
          value={descuento}
          onChange={(e) => setDescuento(e.target.value)}
        />
        <TextField
          label="Cantidad de cupones"
          type="number"
          min={1}
          max={100}
          value={cantidad}
          onChange={(e) => setCantidad(e.target.value)}
        />
        <div className="sm:col-span-2">
          <Button
            type="submit"
            loading={generar.isPending}
            disabled={!puedeGenerar}
            disabledReason="Completá el descuento (de 1 a 100) y la cantidad de cupones."
          >
            Generar cupones
          </Button>
        </div>
      </form>

      <div className="mt-4 space-y-3">
        {generar.isError && <Alert kind="error">{errorMessage(generar.error)}</Alert>}
        {errorPdf && <Alert kind="error">{errorPdf}</Alert>}
      </div>

      <h2 className="mt-8 font-medium text-ink">Cupones</h2>
      {cupones.isPending && <LoadingRows rows={3} label="Cargando…" />}
      {cupones.isError && (
        <ErrorState onRetry={() => void cupones.refetch()} retrying={cupones.isFetching}>
          {errorMessage(cupones.error)}
        </ErrorState>
      )}
      {cupones.data?.length === 0 && (
        <EmptyState>
          <p>Todavía no hay cupones generados.</p>
          <p className="mt-1">Generá el primer lote con el formulario de arriba.</p>
        </EmptyState>
      )}
      <ul className="mt-2 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {cupones.data?.map((cupon) => (
          <li
            key={cupon.codigo}
            className="flex gap-3 rounded-card border border-hair bg-panel p-3 shadow-card"
          >
            {cupon.qr && (
              <img src={cupon.qr} alt={`QR del cupón ${cupon.codigo}`} className="h-20 w-20" />
            )}
            <div className="min-w-0 text-sm">
              <p className="font-semibold text-ink">{cupon.codigo}</p>
              <p>
                {cupon.descuento}% · <StatusBadge kind="cupon" status={cupon.estado} />
              </p>
              <Button
                variant="ghost"
                className="-ml-4 mt-1"
                onClick={() => {
                  setErrorPdf(null)
                  downloadFile(cupon.pdf_url, `cupon-${cupon.codigo}.pdf`).catch((error: Error) =>
                    setErrorPdf(errorMessage(error)),
                  )
                }}
              >
                Descargar PDF
              </Button>
            </div>
          </li>
        ))}
      </ul>
    </section>
  )
}
