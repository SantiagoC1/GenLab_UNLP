import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Alert } from '../../components/Alert'
import { ComprobanteButton } from '../../components/ComprobanteButton'
import { StatusBadge } from '../../components/ui'
import { ErrorState } from '../../components/ErrorState'
import { Button } from '../../components/Button'
import { FileField } from '../../components/FileField'
import { SelectField } from '../../components/SelectField'
import { TextField } from '../../components/TextField'
import { api, json, errorMessage } from '../../lib/api'
import type { Cupon } from '../../lib/cupones'
import { downloadFile } from '../../lib/download'
import { formatearArs, formatearUsd } from '../../lib/montos'
import { MIS_ESTUDIOS_KEY, useMisEstudios, useModoDePago } from '../../lib/presupuesto'
import { describirMetodo } from '../../lib/mercadopago'
import { LoadingRows } from '../../components/Skeleton'
import { PageHeader } from '../../components/PageHeader'
import { formatDateTime } from '../../components/ui/format'
import { ImporteAPagar, NotaDeFinanciacion, ResumenDelPago } from './DetalleDelCobro'

interface Pago {
  estudio_id: number
  estado: string
  importe_original_usd: number
  importe_usd: number
  importe_original_ars?: number
  importe_ars?: number
  total_pagado_ars?: number
  cupon: string | null
  cupon_informado: boolean
  metodo: string
  pagado_en: string
}

const METODOS = [
  { valor: 'tarjeta_credito', texto: 'Tarjeta de crédito' },
  { valor: 'tarjeta_debito', texto: 'Tarjeta de débito' },
  { valor: 'transferencia', texto: 'Transferencia' },
]

export default function PagoPantalla() {
  const queryClient = useQueryClient()
  const estudios = useMisEstudios()
  const modoDePago = useModoDePago()
  const [estudioId, setEstudioId] = useState<number | null>(null)
  const [metodo, setMetodo] = useState(METODOS[0].valor)
  const [codigo, setCodigo] = useState('')

  // M5-RF3: the coupons the treating doctor gave to the patient are published here.
  const cupones = useQuery({
    queryKey: ['cupones', 'asignados'],
    queryFn: () => api<Cupon[]>('/cupones/asignados'),
  })

  const refrescar = () => queryClient.invalidateQueries({ queryKey: MIS_ESTUDIOS_KEY })

  const pagar = useMutation({
    mutationFn: (estudio: number) =>
      api<Pago>(`/presupuesto_pago/mis-estudios/${estudio}/pago`, {
        method: 'POST',
        ...json({ metodo }),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['cupones', 'asignados'] })
      return refrescar()
    },
  })

  const aplicarCodigo = useMutation({
    mutationFn: (datos: { estudio: number; codigo: string }) =>
      api(`/presupuesto_pago/mis-estudios/${datos.estudio}/cupon`, {
        method: 'POST',
        ...json({ codigo: datos.codigo }),
      }),
    onSuccess: () => {
      setCodigo('')
      return refrescar()
    },
  })

  const aplicarPdf = useMutation({
    mutationFn: (datos: { estudio: number; archivo: File }) =>
      api(`/presupuesto_pago/mis-estudios/${datos.estudio}/cupon-pdf`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/pdf' },
        body: datos.archivo,
      }),
    onSuccess: refrescar,
  })

  const quitar = useMutation({
    mutationFn: (estudio: number) =>
      api(`/presupuesto_pago/mis-estudios/${estudio}/cupon`, { method: 'DELETE' }),
    onSuccess: refrescar,
  })

  // A study with a coverage in progress cannot be paid privately.
  const pagables = (estudios.data ?? []).filter(
    (e) => e.estado === 'Creado' && e.importe_usd !== null && e.cobertura === null,
  )
  const estudio = pagables.find((e) => e.id === (estudioId ?? pagables[0]?.id))
  const pagados = (estudios.data ?? []).filter((e) => e.pago)
  const aplicado = estudio?.cupon_aplicado ?? null
  const importe = aplicado ? aplicado.importe_con_descuento_usd : estudio?.importe_usd
  const importeArs = aplicado ? aplicado.importe_con_descuento_ars : estudio?.importe_ars
  // The simulated payment only exists with the simulator of Mercado Pago, except to close a study a
  // full coupon leaves at zero. Until the backend answers it is not offered.
  const simuladorActivo = modoDePago.data?.pago_simulado_disponible === true
  const sinCosto = !simuladorActivo && importe === 0
  const pagoSimulado = simuladorActivo || sinCosto
  const errorCupon = aplicarCodigo.error ?? aplicarPdf.error ?? quitar.error

  function aplicar(codigoCupon: string) {
    if (!estudio) return
    aplicarPdf.reset()
    quitar.reset()
    aplicarCodigo.mutate({ estudio: estudio.id, codigo: codigoCupon })
  }

  return (
    <section>
      <PageHeader title="Pagar el estudio" reference="Escenarios 13 y 14 · M4-RF5, RF6" />

      <div className="mt-4 space-y-3">
        {estudios.isPending && <LoadingRows rows={3} label="Cargando…" />}
        {estudios.isError && (
          <ErrorState onRetry={() => void estudios.refetch()} retrying={estudios.isFetching}>
            {errorMessage(estudios.error)}
          </ErrorState>
        )}
        {pagar.isError && <Alert kind="error">{errorMessage(pagar.error)}</Alert>}
        {pagar.isSuccess && (
          <Alert kind="success">
            Pago registrado: {formatearUsd(pagar.data.importe_usd)}
            {pagar.data.total_pagado_ars !== undefined &&
              ` (${formatearArs(pagar.data.total_pagado_ars)} en total)`}
            .{pagar.data.cupon && ` Se informó el uso del cupón ${pagar.data.cupon}.`} Tu estudio
            está Pagado y ya podés{' '}
            <Link to="/paciente/turno" className="font-medium underline">
              sacar tu turno de extracción
            </Link>
            .
          </Alert>
        )}
        {pagar.isSuccess && <ComprobanteButton estudioId={pagar.data.estudio_id} />}
      </div>

      {estudios.data && !estudio && !pagar.isSuccess && (
        <p className="mt-4 text-sm text-muted">No tenés estudios para pagar.</p>
      )}

      {estudio && (
        <div className="mt-6 max-w-md space-y-6">
          {pagables.length > 1 && (
            <SelectField
              label="Estudio"
              value={estudio.id}
              onChange={(e) => setEstudioId(Number(e.target.value))}
            >
              {pagables.map((e) => (
                <option key={e.id} value={e.id}>
                  Estudio {e.id}
                </option>
              ))}
            </SelectField>
          )}

          <div className="space-y-2 text-sm text-ink">
            <ImporteAPagar
              originalUsd={estudio.importe_usd ?? 0}
              originalArs={aplicado ? aplicado.importe_original_ars : estudio.importe_ars}
              usd={importe ?? 0}
              ars={importeArs}
              cupon={aplicado}
            />
            <NotaDeFinanciacion />
          </div>

          <fieldset className="space-y-3 rounded-card border border-hair bg-panel shadow-card p-3">
            <legend className="px-1 text-sm font-medium text-ink">Cupón de descuento</legend>
            <form
              className="flex items-end gap-2"
              onSubmit={(event) => {
                event.preventDefault()
                if (codigo.trim()) aplicar(codigo.trim())
              }}
            >
              <div className="flex-1">
                <TextField
                  label="Código del cupón"
                  value={codigo}
                  onChange={(e) => setCodigo(e.target.value)}
                />
              </div>
              <Button
                type="submit"
                variant="secondary"
                loading={aplicarCodigo.isPending}
                disabled={!codigo.trim()}
              >
                Aplicar cupón
              </Button>
            </form>
            <FileField
              label="O adjuntá el PDF del cupón"
              accept="application/pdf"
              disabled={aplicarPdf.isPending}
              onChange={(e) => {
                const archivo = e.target.files?.[0]
                if (archivo) {
                  aplicarCodigo.reset()
                  quitar.reset()
                  aplicarPdf.mutate({ estudio: estudio.id, archivo })
                }
                e.target.value = ''
              }}
            />
            {errorCupon && <Alert kind="error">{errorMessage(errorCupon)}</Alert>}
            {aplicado && (
              <Button
                variant="secondary"
                loading={quitar.isPending}
                onClick={() => {
                  aplicarCodigo.reset()
                  aplicarPdf.reset()
                  quitar.mutate(estudio.id)
                }}
              >
                Quitar el cupón
              </Button>
            )}
          </fieldset>

          {!pagoSimulado && (
            <p className="text-sm text-ink">
              Para pagar el estudio usá{' '}
              <Link
                to="/paciente/pagar-con-mercadopago"
                className="font-medium text-brand underline"
              >
                Pagar con Mercado Pago
              </Link>
              . Acá podés aplicar tu cupón de descuento antes de pagar.
            </p>
          )}

          {pagoSimulado && (
            <form
              className="space-y-4"
              onSubmit={(event) => {
                event.preventDefault()
                pagar.mutate(estudio.id)
              }}
            >
              {sinCosto ? (
                <p className="text-sm text-ink">
                  El cupón cubre todo el importe: no hay nada para cobrar.
                </p>
              ) : (
                <>
                  <SelectField
                    label="Método de pago"
                    value={metodo}
                    onChange={(e) => setMetodo(e.target.value)}
                  >
                    {METODOS.map((m) => (
                      <option key={m.valor} value={m.valor}>
                        {m.texto}
                      </option>
                    ))}
                  </SelectField>
                  <p className="text-xs text-muted">
                    El pago es simulado: no se cobra nada, pero queda asentado en el registro
                    financiero.
                  </p>
                </>
              )}
              <Button type="submit" loading={pagar.isPending}>
                {sinCosto
                  ? 'Confirmar el estudio sin costo'
                  : `Pagar ${formatearUsd(importe ?? 0)}`}
              </Button>
            </form>
          )}
        </div>
      )}

      {pagados.length > 0 && (
        <div className="mt-8">
          <h2 className="font-medium text-ink">Estudios pagados</h2>
          <ul className="mt-2 grid gap-3 sm:grid-cols-2">
            {pagados.map((e) => (
              <li
                key={e.id}
                className="rounded-card border border-hair bg-panel p-3 text-sm text-ink shadow-card"
              >
                <p className="mb-2 font-semibold">
                  Estudio {e.id}
                  {e.pago?.pagado_en && ` · ${formatDateTime(e.pago.pagado_en)}`}
                </p>
                {e.pago && (
                  <>
                    <ResumenDelPago
                      usd={e.pago.importe_usd}
                      cupon={e.pago.cupon}
                      ars={e.pago.importe_ars}
                      cuotas={e.pago.cuotas}
                      valorCuota={e.pago.valor_cuota}
                      totalPagadoArs={e.pago.total_pagado_ars}
                    />
                    <p className="mt-2 text-muted">{describirMetodo(e.pago.metodo)}</p>
                  </>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}

      {cupones.data && cupones.data.length > 0 && (
        <div className="mt-8">
          <h2 className="font-medium text-ink">Mis cupones de descuento</h2>
          <ul className="mt-2 grid gap-3 sm:grid-cols-2">
            {cupones.data.map((cupon) => (
              <li
                key={cupon.codigo}
                className="flex gap-3 rounded-card border border-hair bg-panel shadow-card p-3"
              >
                {cupon.qr && (
                  <img src={cupon.qr} alt={`QR del cupón ${cupon.codigo}`} className="h-16 w-16" />
                )}
                <div className="text-sm">
                  <p className="font-semibold text-ink">{cupon.codigo}</p>
                  <p>
                    {cupon.descuento}% de descuento ·{' '}
                    <StatusBadge kind="cupon" status={cupon.estado} />
                  </p>
                  <div className="mt-1 flex gap-3">
                    {estudio && cupon.estado === 'Vigente' && (
                      <Button variant="ghost" onClick={() => aplicar(cupon.codigo)}>
                        Usar este cupón
                      </Button>
                    )}
                    <Button
                      variant="ghost"
                      onClick={() => {
                        downloadFile(cupon.pdf_url, `cupon-${cupon.codigo}.pdf`).catch(() => {})
                      }}
                    >
                      Descargar PDF
                    </Button>
                  </div>
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  )
}
