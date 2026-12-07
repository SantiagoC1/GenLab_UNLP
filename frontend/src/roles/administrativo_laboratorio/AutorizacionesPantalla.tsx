import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Alert } from '../../components/Alert'
import { ErrorState } from '../../components/ErrorState'
import { Button } from '../../components/Button'
import { FIELD_CLASS, TextField } from '../../components/TextField'
import { useToast } from '../../components/toast-context'
import { ConfirmDialog } from '../../components/ui/ConfirmDialog'
import { api, errorMessage, json } from '../../lib/api'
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
  porcentaje?: number | null
}

/** What the obras sociales module says about the request of a study. */
interface EstadoSolicitud {
  estudio_id: number
  estado_estudio: string
  estado_solicitud: 'pendiente' | 'autorizada' | 'rechazada' | 'demanda_en_curso'
  porcentaje: number | null
  motivo_rechazo: string | null
  demandas_presentadas: number
  // True if the obra social had already answered outside GenLab and the study was updated now.
  actualizado: boolean
}

const RAIZ = '/presupuesto_pago'
const PENDIENTES_KEY = ['autorizaciones', 'pendientes']
/** The obras sociales module asks for at least this many characters in a rejection motivo. */
const MOTIVO_MINIMO = 3
const ESTADOS_DE_LA_SOLICITUD: Record<EstadoSolicitud['estado_solicitud'], string> = {
  pendiente: 'Pendiente',
  autorizada: 'Autorizada',
  rechazada: 'Rechazada',
  demanda_en_curso: 'Demanda en curso',
}
const ACLARACION_DEL_PORCENTAJE =
  'Es opcional. Si lo dejás vacío, la obra social usa su porcentaje habitual. Se guarda el ' +
  'porcentaje que responde el módulo de obras sociales, redondeado a un número entero (por ' +
  'ejemplo, 72,5 se guarda como 73).'

/** Optional number from 0 to 100 with up to 2 decimals (a comma is accepted as the separator). */
function validarPorcentaje(texto: string): { valor: number | null; error: string | null } {
  const limpio = texto.trim().replace(',', '.')
  if (limpio === '') return { valor: null, error: null }
  if (!/^\d+(\.\d{1,2})?$/.test(limpio)) {
    return { valor: null, error: 'Ingresá un número de 0 a 100, con hasta 2 decimales.' }
  }
  const valor = Number(limpio)
  if (valor > 100) return { valor: null, error: 'El porcentaje no puede superar el 100.' }
  return { valor, error: null }
}

function resumenDelEstado(e: EstadoSolicitud): string {
  const partes = [`Estado en la obra social: ${ESTADOS_DE_LA_SOLICITUD[e.estado_solicitud]}.`]
  if (e.estado_solicitud === 'autorizada' && e.porcentaje !== null) {
    partes.push(`Cubre el ${e.porcentaje}%.`)
  }
  if (e.motivo_rechazo && e.estado_solicitud !== 'autorizada') {
    partes.push(`Motivo: ${e.motivo_rechazo}`)
  }
  if (e.estado_solicitud === 'demanda_en_curso') {
    partes.push(
      `La obra social todavía no resolvió la demanda (${e.demandas_presentadas} presentada${
        e.demandas_presentadas === 1 ? '' : 's'
      }).`,
    )
  }
  if (e.estado_solicitud === 'pendiente') partes.push('Todavía no respondió.')
  return partes.join(' ')
}

export default function AutorizacionesPantalla() {
  const queryClient = useQueryClient()
  const { notify } = useToast()
  const [searchParams, setSearchParams] = useSearchParams()

  const requestedStudy = searchParams.get('study_id')
  const requestedStudyId =
    requestedStudy !== null && /^\d+$/.test(requestedStudy)
      ? Number(requestedStudy)
      : null

  const seleccionado =
    requestedStudyId !== null &&
    Number.isSafeInteger(requestedStudyId) &&
    requestedStudyId > 0
      ? requestedStudyId
      : null

  function setSeleccionado(studyId: number | null) {
    setSearchParams(
      (previous) => {
        const next = new URLSearchParams(previous)

        if (studyId === null) {
          next.delete('study_id')
        } else {
          next.set('study_id', String(studyId))
        }

        return next
      },
      { replace: true },
    )
  }

  // The administrative user must explicitly select the insurance provider's response.
  const [resultado, setResultado] = useState<'Autorizado' | 'Rechazado' | ''>('')
  const [confirmando, setConfirmando] = useState(false)
  const [motivo, setMotivo] = useState('')
  const [motivoTocado, setMotivoTocado] = useState(false)
  const [porcentaje, setPorcentaje] = useState('')
  const [errorDescarga, setErrorDescarga] = useState<string | null>(null)
  // The last refresh result and whether the study was removed from the pending tray.
  const [estado, setEstado] = useState<EstadoSolicitud | null>(null)
  const [resolvedStudyId, setResolvedStudyId] = useState<number | null>(null)

  useEffect(() => {
    if (resolvedStudyId !== null && seleccionado !== resolvedStudyId) {
      setResolvedStudyId(null)
    }
  }, [resolvedStudyId, seleccionado])

  const bandeja = useQuery({
    queryKey: PENDIENTES_KEY,
    queryFn: () => api<Pendiente[]>(`${RAIZ}/autorizaciones-pendientes`),
  })

  const estudio = bandeja.data?.find((p) => p.estudio_id === seleccionado)

  const requestedStudyUnavailable =
    requestedStudy !== null &&
    bandeja.isSuccess &&
    !bandeja.isFetching &&
    estudio === undefined &&
    (resolvedStudyId === null || seleccionado !== resolvedStudyId)
  const conPorcentaje = Boolean(estudio?.con_demanda) && resultado === 'Autorizado'
  const motivoLimpio = motivo.trim()
  const errorDelMotivo =
    resultado === 'Rechazado' && motivoLimpio.length < MOTIVO_MINIMO
      ? motivoTocado || motivoLimpio.length > 0
        ? `El motivo necesita al menos ${MOTIVO_MINIMO} caracteres.`
        : null
      : null
  const faltaMotivo = resultado === 'Rechazado' && motivoLimpio.length < MOTIVO_MINIMO
  const { valor: porcentajeValido, error: errorDelPorcentaje } = conPorcentaje
    ? validarPorcentaje(porcentaje)
    : { valor: null, error: null }

  const registrar = useMutation({
    mutationFn: (id: number) =>
      api<Registrada>(`${RAIZ}/estudios/${id}/autorizacion`, {
        method: 'POST',
        ...json({
          resultado,
          ...(resultado === 'Rechazado' ? { motivo: motivoLimpio } : {}),
          ...(conPorcentaje && porcentajeValido !== null ? { porcentaje: porcentajeValido } : {}),
        }),
      }),
    onSuccess: (data) => {
      setResolvedStudyId(data.estudio_id)
      limpiarFormulario()
      setSeleccionado(null)
      return queryClient.invalidateQueries({ queryKey: PENDIENTES_KEY })
    },
  })

  const actualizar = useMutation({
    mutationFn: (id: number) =>
      api<EstadoSolicitud>(`${RAIZ}/estudios/${id}/autorizacion/actualizar-estado`, {
        method: 'POST',
      }),
    onSuccess: (datos) => {
      setEstado(datos)
      if (datos.actualizado) {
        // The health insurance provider answered outside GenLab.
        setResolvedStudyId(datos.estudio_id)
        notify('La obra social ya había respondido: el estudio se actualizó.')
        setSeleccionado(null)
        return queryClient.invalidateQueries({ queryKey: PENDIENTES_KEY })
      }
    },
  })

  function limpiarFormulario() {
    setMotivo('')
    setMotivoTocado(false)
    setPorcentaje('')
    setResultado('')
    setConfirmando(false)
  }

  const huboCambioAfuera = actualizar.isSuccess && actualizar.data.actualizado
  const bloqueado =
    resultado === '' ||
    faltaMotivo ||
    errorDelPorcentaje !== null ||
    actualizar.isPending ||
    registrar.isPending
  // Why "Registrar la respuesta" is disabled, said next to the button.
  const motivoDelBloqueo = actualizar.isPending
    ? 'Esperá a que termine la consulta a la obra social.'
    : resultado === ''
      ? 'Elegí si la obra social autorizó o rechazó.'
      : faltaMotivo
        ? `Escribí el motivo del rechazo (al menos ${MOTIVO_MINIMO} caracteres).`
        : errorDelPorcentaje !== null
          ? 'Corregí el porcentaje de cobertura.'
          : undefined

  return (
    <section>
      <PageHeader
        title="Registrar la autorización de la obra social"
        reference="Escenarios 18 y 19 · M4-RF7, RF8"
      />

      <div className="mt-4 space-y-3">
        {requestedStudyUnavailable && (
          <>
            <Alert kind="info">
              El estudio solicitado no está disponible para autorización.
            </Alert>

            <Button
              variant="secondary"
              onClick={() => setSeleccionado(null)}
            >
              Ver todas las autorizaciones pendientes
            </Button>
          </>
        )}

        {registrar.isError && (
          <Alert kind="error">{errorMessage(registrar.error)}</Alert>
        )}

        {actualizar.isError && (
          <Alert kind="error">{errorMessage(actualizar.error)}</Alert>
        )}
        {registrar.isSuccess && (
          <Alert kind="success">
            Respuesta registrada: estudio {registrar.data.resultado}
            {registrar.data.porcentaje != null &&
              ` (la obra social cubre el ${registrar.data.porcentaje}%)`}
            .
            {registrar.data.paciente_avisado
              ? ' El paciente recibió un aviso.'
              : ' No se pudo avisar al paciente.'}
          </Alert>
        )}
        {huboCambioAfuera && estado && (
          <Alert kind="success">
            La obra social ya había respondido fuera de GenLab. {resumenDelEstado(estado)} El
            estudio {estado.estudio_id} pasó a {estado.estado_estudio}.
          </Alert>
        )}
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <div>
          <h2 className="font-medium text-ink">Autorizaciones pendientes</h2>
          {bandeja.isPending && <LoadingRows rows={3} label="Cargando…" />}
          {bandeja.isError && (
            <ErrorState onRetry={() => void bandeja.refetch()} retrying={bandeja.isFetching}>
              {errorMessage(bandeja.error)}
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
                    actualizar.reset()
                    setEstado(null)
                    limpiarFormulario()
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
              setMotivoTocado(true)
              if (bloqueado) return
              // Authorizing or rejecting is final and notifies the patient: ask first.
              setConfirmando(true)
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

            <div className="space-y-2 rounded-md bg-panel-2 p-3">
              <p className="text-muted">
                Si la obra social ya respondió por otro medio, consultá su módulo antes de registrar
                la respuesta.
              </p>
              <Button
                variant="secondary"
                loading={actualizar.isPending}
                disabled={registrar.isPending}
                onClick={() => {
                  registrar.reset()
                  actualizar.mutate(estudio.estudio_id)
                }}
              >
                Actualizar estado
              </Button>
              {actualizar.isPending && (
                <p role="status" className="text-muted">
                  Consultando a la obra social…
                </p>
              )}
              {estado && estado.estudio_id === estudio.estudio_id && !estado.actualizado && (
                <Alert kind="info">{resumenDelEstado(estado)}</Alert>
              )}
            </div>

            {estudio.con_demanda ? (
              <div className="space-y-1 rounded-md bg-panel-2 p-3">
                <p>
                  El estudio fue rechazado: <em>{estudio.motivo_rechazo}</em>
                </p>
                <p>
                  El paciente adjuntó una demanda ({estudio.demanda_nombre}) para pedir la
                  reautorización.
                </p>
                <Button
                  variant="ghost"
                  onClick={() => {
                    setErrorDescarga(null)
                    downloadFile(
                      `${RAIZ}/estudios/${estudio.estudio_id}/demanda`,
                      `demanda-estudio-${estudio.estudio_id}.pdf`,
                    ).catch((error: unknown) => setErrorDescarga(errorMessage(error)))
                  }}
                >
                  Descargar la demanda
                </Button>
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
            {conPorcentaje && (
              <div>
                <TextField
                  label="Porcentaje de cobertura de la demanda (opcional)"
                  inputMode="decimal"
                  autoComplete="off"
                  placeholder="Por ejemplo, 100"
                  value={porcentaje}
                  error={errorDelPorcentaje ?? undefined}
                  onChange={(e) => setPorcentaje(e.target.value)}
                />
                <p className="mt-1 text-sm text-muted">{ACLARACION_DEL_PORCENTAJE}</p>
              </div>
            )}
            {resultado === 'Rechazado' && (
              <div>
                <label htmlFor="motivo" className="block font-medium text-ink">
                  Motivo del rechazo
                </label>
                <textarea
                  id="motivo"
                  rows={3}
                  maxLength={500}
                  aria-invalid={errorDelMotivo ? true : undefined}
                  aria-describedby="motivo-ayuda"
                  className={FIELD_CLASS}
                  value={motivo}
                  onChange={(e) => setMotivo(e.target.value)}
                  onBlur={() => setMotivoTocado(true)}
                />
                <p
                  id="motivo-ayuda"
                  className={`mt-1 text-sm ${errorDelMotivo ? 'text-error' : 'text-muted'}`}
                >
                  {errorDelMotivo ?? `Mínimo ${MOTIVO_MINIMO} caracteres (lo pide el módulo).`}
                </p>
              </div>
            )}
            <Button
              type="submit"
              loading={registrar.isPending}
              disabled={bloqueado}
              disabledReason={motivoDelBloqueo}
            >
              Registrar la respuesta
            </Button>
          </form>
        )}
      </div>
      <ConfirmDialog
        open={confirmando && estudio !== undefined && resultado !== ''}
        title={
          resultado === 'Rechazado'
            ? `¿Registrar el rechazo del estudio ${estudio?.estudio_id}?`
            : `¿Registrar la autorización del estudio ${estudio?.estudio_id}?`
        }
        confirmLabel={
          resultado === 'Rechazado' ? 'Registrar el rechazo' : 'Registrar la autorización'
        }
        variant={resultado === 'Rechazado' ? 'destructive' : 'default'}
        loading={registrar.isPending}
        onConfirm={() => {
          if (!estudio) return
          actualizar.reset()
          setEstado(null)
          registrar.mutate(estudio.estudio_id, { onSettled: () => setConfirmando(false) })
        }}
        onCancel={() => setConfirmando(false)}
      >
        {resultado === 'Rechazado'
          ? `La obra social de ${estudio?.paciente} rechazó la cobertura. Se registra el motivo y se avisa al paciente. No se puede deshacer.`
          : `La obra social de ${estudio?.paciente} autorizó la cobertura. El estudio pasa a Autorizado y se avisa al paciente. No se puede deshacer.`}
      </ConfirmDialog>
    </section>
  )
}
