import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Alert } from '../../components/Alert'
import { ErrorState } from '../../components/ErrorState'
import { Button } from '../../components/Button'
import { FIELD_CLASS } from '../../components/TextField'
import { api, json } from '../../lib/api'
import { downloadFile } from '../../lib/download'
import { LoadingRows } from '../../components/Skeleton'
import { PageHeader } from '../../components/PageHeader'

interface Pendiente {
  estudio_id: number
  paciente: string
  obra_social: string
  porcentaje: number
  importe_usd: number
  estado_estudio: string
  motivo_rechazo: string | null
  con_demanda: boolean
  demanda_nombre: string | null
}

interface Registrada {
  estudio_id: number
  estado: string
  resultado: string
  paciente_avisado: boolean
}

const RAIZ = '/presupuesto_pago'
const PENDIENTES_KEY = ['autorizaciones', 'pendientes']

export default function AutorizacionesPantalla() {
  const queryClient = useQueryClient()
  const [seleccionado, setSeleccionado] = useState<number | null>(null)
  const [resultado, setResultado] = useState<'Autorizado' | 'Rechazado'>('Autorizado')
  const [motivo, setMotivo] = useState('')
  const [errorDescarga, setErrorDescarga] = useState<string | null>(null)

  const bandeja = useQuery({
    queryKey: PENDIENTES_KEY,
    queryFn: () => api<Pendiente[]>(`${RAIZ}/autorizaciones-pendientes`),
  })

  const registrar = useMutation({
    mutationFn: (estudio: number) =>
      api<Registrada>(`${RAIZ}/estudios/${estudio}/autorizacion`, {
        method: 'POST',
        ...json({ resultado, ...(resultado === 'Rechazado' ? { motivo: motivo.trim() } : {}) }),
      }),
    onSuccess: () => {
      setSeleccionado(null)
      setMotivo('')
      setResultado('Autorizado')
      return queryClient.invalidateQueries({ queryKey: PENDIENTES_KEY })
    },
  })

  const estudio = bandeja.data?.find((p) => p.estudio_id === seleccionado)
  const faltaMotivo = resultado === 'Rechazado' && motivo.trim() === ''

  return (
    <section>
      <PageHeader
        title="Registrar la autorización de la obra social"
        reference="Escenario 18 · M4-RF7"
      />

      <div className="mt-4 space-y-3">
        {registrar.isError && <Alert kind="error">{registrar.error.message}</Alert>}
        {registrar.isSuccess && (
          <Alert kind="success">
            Respuesta registrada: estudio {registrar.data.resultado}.
            {registrar.data.paciente_avisado
              ? ' El paciente recibió un aviso.'
              : ' No se pudo avisar al paciente.'}
          </Alert>
        )}
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <div>
          <h2 className="font-medium text-ink">Autorizaciones pendientes</h2>
          {bandeja.isPending && <LoadingRows rows={3} label="Cargando…" />}
          {bandeja.isError && (
            <ErrorState onRetry={() => void bandeja.refetch()} retrying={bandeja.isFetching}>
              {bandeja.error.message}
            </ErrorState>
          )}
          {bandeja.data?.length === 0 && (
            <p className="mt-2 text-sm text-muted">No hay autorizaciones pendientes.</p>
          )}
          <ul className="mt-2 divide-y divide-hair rounded-lg border border-hair empty:hidden">
            {bandeja.data?.map((p) => (
              <li key={p.estudio_id}>
                <button
                  type="button"
                  aria-pressed={seleccionado === p.estudio_id}
                  onClick={() => {
                    registrar.reset()
                    setErrorDescarga(null)
                    setSeleccionado(p.estudio_id)
                  }}
                  className="flex w-full justify-between gap-4 p-3 text-left text-sm hover:bg-panel-2 aria-pressed:bg-panel-2"
                >
                  <span>
                    Estudio {p.estudio_id} · {p.paciente}
                  </span>
                  <span className="text-muted">
                    {p.obra_social}
                    {p.con_demanda && ' · con demanda'}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </div>

        {estudio && (
          <form
            className="space-y-4 rounded-card border border-hair bg-panel shadow-card p-4 text-sm"
            onSubmit={(event) => {
              event.preventDefault()
              if (!faltaMotivo) registrar.mutate(estudio.estudio_id)
            }}
          >
            <h2 className="font-medium text-ink">Respuesta de la obra social</h2>
            <p>
              Paciente: <strong>{estudio.paciente}</strong>
              <br />
              Obra social: <strong>{estudio.obra_social}</strong> (cubre el {estudio.porcentaje}%)
              <br />
              Importe del presupuesto: USD {estudio.importe_usd}
            </p>
            {estudio.con_demanda ? (
              <div className="space-y-1 rounded-md bg-panel-2 p-3">
                <p>
                  El estudio fue rechazado: <em>{estudio.motivo_rechazo}</em>
                </p>
                <p>
                  El paciente adjuntó una demanda ({estudio.demanda_nombre}) para pedir la
                  reautorización.
                </p>
                <button
                  type="button"
                  className="text-brand underline"
                  onClick={() => {
                    setErrorDescarga(null)
                    downloadFile(
                      `${RAIZ}/estudios/${estudio.estudio_id}/demanda`,
                      `demanda-estudio-${estudio.estudio_id}.pdf`,
                    ).catch((error: Error) => setErrorDescarga(error.message))
                  }}
                >
                  Descargar la demanda
                </button>
                {errorDescarga && <Alert kind="error">{errorDescarga}</Alert>}
              </div>
            ) : (
              <p className="text-muted">
                Gestioná la autorización por teléfono con la obra social y registrá acá su
                respuesta.
              </p>
            )}
            <fieldset className="space-y-1">
              <legend className="font-medium text-ink">Respuesta</legend>
              {(['Autorizado', 'Rechazado'] as const).map((opcion) => (
                <label key={opcion} className="flex items-center gap-2">
                  <input
                    type="radio"
                    name="resultado"
                    value={opcion}
                    checked={resultado === opcion}
                    onChange={() => setResultado(opcion)}
                  />
                  {opcion}
                </label>
              ))}
            </fieldset>
            {resultado === 'Rechazado' && (
              <div>
                <label htmlFor="motivo" className="block font-medium text-ink">
                  Motivo del rechazo
                </label>
                <textarea
                  id="motivo"
                  rows={3}
                  maxLength={500}
                  className={FIELD_CLASS}
                  value={motivo}
                  onChange={(e) => setMotivo(e.target.value)}
                />
              </div>
            )}
            <Button type="submit" loading={registrar.isPending} disabled={faltaMotivo}>
              Registrar la respuesta
            </Button>
          </form>
        )}
      </div>
    </section>
  )
}
