import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Alert } from '../../components/Alert'
import { Badge } from '../../components/Badge'
import { Button } from '../../components/Button'
import { ErrorState } from '../../components/ErrorState'
import { PageContainer } from '../../components/PageContainer'
import { SelectField } from '../../components/SelectField'
import { Stepper } from '../../components/Stepper'
import { TextField } from '../../components/TextField'
import { EmptyState, Icon, PageHeader, Skeleton } from '../../components/ui'
import { api, ApiError, json, errorMessage } from '../../lib/api'
import {
  HORIZONTE_DIAS,
  formatearFechaCorta,
  formatearFechaHora,
  describirRemuestreo,
  formatearHora,
  HABILITADOS_KEY,
  hoyEnArgentina,
  sumarDias,
  type Habilitado,
  type Laboratorio,
  type Turno,
  yaPaso,
} from '../../lib/turnos'

interface TurnosLibres {
  laboratorio_id: number
  fecha: string
  turnos: string[]
  motivo: string | null
}

/** How many laboratories are shown at first and each time "Ver más" is pressed. */
const PAGINA = 12
const PASOS = ['Laboratorio', 'Día y hora', 'Confirmar']

const LINK_BUTTON =
  'press inline-flex min-h-11 items-center justify-center gap-2 rounded-control px-4 py-2 text-sm font-medium'

function taken(error: unknown): boolean {
  return error instanceof ApiError && error.code === 'turno_ocupado'
}

/** Lowercase without accents, so "cordoba" finds "Córdoba". */
function normalizar(texto: string): string {
  return texto
    .normalize('NFD')
    .replace(/\p{Diacritic}/gu, '')
    .toLowerCase()
}

export default function TurnoPantalla() {
  const queryClient = useQueryClient()
  const hoy = hoyEnArgentina()
  const [estudioId, setEstudioId] = useState<number | null>(null)
  const [provincia, setProvincia] = useState('')
  const [busqueda, setBusqueda] = useState('')
  const [limite, setLimite] = useState(PAGINA)
  const [paso, setPaso] = useState(0)
  const [laboratorio, setLaboratorio] = useState<Laboratorio | null>(null)
  const [fecha, setFecha] = useState(hoy)
  const [inicio, setInicio] = useState<string | null>(null)
  const titulo = useRef<HTMLHeadingElement>(null)

  const habilitados = useQuery({
    queryKey: HABILITADOS_KEY,
    queryFn: () => api<Habilitado[]>('/turnos/habilitados'),
  })
  const laboratorios = useQuery({
    queryKey: ['turnos', 'laboratorios'],
    queryFn: () => api<Laboratorio[]>('/turnos/laboratorios'),
  })
  const libres = useQuery({
    queryKey: ['turnos', 'libres', laboratorio?.id, fecha],
    queryFn: () =>
      api<TurnosLibres>(`/turnos/laboratorios/${laboratorio?.id}/turnos-libres?fecha=${fecha}`),
    enabled: laboratorio !== null && fecha !== '',
  })

  const reservar = useMutation({
    mutationFn: (datos: { estudio: number; laboratorio: number; inicio: string }) =>
      api<Turno>('/turnos/reservas', {
        method: 'POST',
        ...json({
          estudio_id: datos.estudio,
          laboratorio_id: datos.laboratorio,
          inicio: datos.inicio,
        }),
      }),
    onSuccess: () => {
      setInicio(null)
      return queryClient.invalidateQueries({ queryKey: ['turnos'] })
    },
    onError: (error) => {
      // M6-RF5: if someone took the appointment first, show the free ones again. In any case
      // the person goes back to the step of the day and time to choose another.
      setInicio(null)
      setPaso(1)
      if (taken(error)) {
        return queryClient.invalidateQueries({ queryKey: ['turnos', 'libres'] })
      }
    },
  })

  // When the step changes the focus goes to its title, so a keyboard or screen reader user lands on it.
  useEffect(() => {
    if (paso > 0 || reservar.isSuccess) titulo.current?.focus()
  }, [paso, reservar.isSuccess])

  const estudio = habilitados.data?.some((h) => h.estudio_id === estudioId)
    ? estudioId
    : (habilitados.data?.[0]?.estudio_id ?? null)
  const provincias = [...new Set((laboratorios.data ?? []).map((l) => l.provincia))].sort()
  const texto = normalizar(busqueda.trim())
  const coinciden = (laboratorios.data ?? []).filter(
    (l) => (!provincia || l.provincia === provincia) && normalizar(l.nombre).includes(texto),
  )
  const visibles = coinciden.slice(0, limite)
  const hayFiltros = provincia !== '' || texto !== ''

  const motivoDeshabilitado =
    reservar.isError && taken(reservar.error)
      ? 'Ese horario ya no está disponible: elegí otro de la lista.'
      : 'Elegí un horario para continuar.'

  const remuestreo = habilitados.data?.find((h) => h.estudio_id === estudio)?.remuestreo_motivo

  function elegirLaboratorio(lab: Laboratorio) {
    reservar.reset()
    setInicio(null)
    setLaboratorio(lab)
    setPaso(1)
  }

  function limpiarFiltros() {
    setProvincia('')
    setBusqueda('')
    setLimite(PAGINA)
  }

  if (reservar.isSuccess) {
    return (
      <PageContainer>
        <PageHeader title="Sacar turno de extracción" />
        <div className="space-y-4 rounded-card border border-hair bg-panel p-5 shadow-card sm:p-6">
          <h2
            ref={titulo}
            tabIndex={-1}
            className="flex items-center gap-2 text-subtitle font-semibold text-ink outline-none"
          >
            <Icon name="check" size={20} className="text-ok" />
            Turno reservado
          </h2>
          <Alert kind="success">
            Turno reservado en {reservar.data.laboratorio.nombre} para el{' '}
            {formatearFechaHora(reservar.data.inicio)}. Te vamos a mandar un recordatorio por mail.
            Tu orden de extracción y el consentimiento informado ya están disponibles.
          </Alert>
          <div className="flex flex-wrap gap-3">
            <Link
              to="/paciente/turnos"
              className={`${LINK_BUTTON} border border-transparent bg-brand-solid text-on-brand hover:bg-brand-hover`}
            >
              Ir a Mis turnos
            </Link>
            <Link
              to="/paciente/documentos"
              className={`${LINK_BUTTON} border border-line bg-panel text-ink hover:bg-panel-2`}
            >
              Descargar documentos
            </Link>
          </div>
        </div>
      </PageContainer>
    )
  }

  return (
    <PageContainer>
      <PageHeader
        title="Sacar turno de extracción"
        description="Elegí el laboratorio, el día y el horario, y confirmá el turno."
      />

      {(habilitados.isError || laboratorios.isError) && (
        <div className="space-y-3">
          {habilitados.isError && (
            <ErrorState
              onRetry={() => void habilitados.refetch()}
              retrying={habilitados.isFetching}
            >
              {errorMessage(habilitados.error)}
            </ErrorState>
          )}
          {laboratorios.isError && (
            <ErrorState
              onRetry={() => void laboratorios.refetch()}
              retrying={laboratorios.isFetching}
            >
              {errorMessage(laboratorios.error)}
            </ErrorState>
          )}
        </div>
      )}

      {habilitados.data && habilitados.data.length === 0 && (
        <p className="text-sm text-muted">
          No tenés estudios habilitados para sacar turno. Un estudio puede sacar turno cuando está
          Pagado o Autorizado.
        </p>
      )}

      {remuestreo && (
        <Alert kind="info">
          Hace falta una nueva muestra: {describirRemuestreo(remuestreo)}. Es el mismo estudio y no
          tiene costo: elegí un nuevo turno de extracción.
        </Alert>
      )}

      {estudio !== null && (
        <div className="space-y-6">
          <Stepper steps={PASOS} current={paso} label="Pasos para sacar el turno" />

          {paso === 0 && (
            <div className="space-y-5">
              <h2 className="text-subtitle font-semibold text-ink">Laboratorios de extracción</h2>
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {habilitados.data && habilitados.data.length > 1 && (
                  <SelectField
                    label="Estudio"
                    value={estudio}
                    onChange={(e) => setEstudioId(Number(e.target.value))}
                  >
                    {habilitados.data.map((h) => (
                      <option key={h.estudio_id} value={h.estudio_id}>
                        Estudio {h.estudio_id}
                      </option>
                    ))}
                  </SelectField>
                )}
                <SelectField
                  label="Provincia"
                  value={provincia}
                  onChange={(e) => {
                    setProvincia(e.target.value)
                    setLimite(PAGINA)
                  }}
                >
                  <option value="">Todo el país</option>
                  {provincias.map((p) => (
                    <option key={p} value={p}>
                      {p}
                    </option>
                  ))}
                </SelectField>
                <TextField
                  label="Buscar por nombre"
                  type="search"
                  value={busqueda}
                  placeholder="Por ejemplo, Córdoba 2"
                  onChange={(e) => {
                    setBusqueda(e.target.value)
                    setLimite(PAGINA)
                  }}
                />
              </div>

              {laboratorios.isPending && (
                <div role="status" className="grid gap-4 sm:grid-cols-2">
                  <span className="sr-only">Cargando…</span>
                  {Array.from({ length: 4 }, (_, i) => (
                    <Skeleton key={i} className="h-40 w-full" />
                  ))}
                </div>
              )}

              {laboratorios.isSuccess && coinciden.length === 0 && (
                <EmptyState
                  icon="mapPin"
                  title={
                    provincia
                      ? 'No hay laboratorios en esta provincia'
                      : hayFiltros
                        ? 'No hay laboratorios con ese nombre'
                        : 'Todavía no hay laboratorios de extracción'
                  }
                  description={
                    hayFiltros ? 'Probá con otra búsqueda o mirá todo el país.' : undefined
                  }
                  action={
                    hayFiltros && (
                      <Button variant="secondary" onClick={limpiarFiltros}>
                        Limpiar filtros
                      </Button>
                    )
                  }
                />
              )}

              {visibles.length > 0 && (
                <ul className="grid gap-4 sm:grid-cols-2">
                  {visibles.map((lab) => {
                    const sinTurnos = !lab.proximo_turno
                    return (
                      <li
                        key={lab.id}
                        className="flex flex-col gap-3 rounded-card border border-hair bg-panel p-4 shadow-card"
                      >
                        <div className="min-w-0 space-y-1">
                          <h3 className="font-semibold text-ink">{lab.nombre}</h3>
                          <p className="text-sm text-ink-soft">{lab.direccion}</p>
                          <p className="flex items-center gap-1.5 text-sm text-muted">
                            <Icon name="mapPin" size={14} />
                            {lab.provincia}
                          </p>
                        </div>
                        <p>
                          {sinTurnos ? (
                            <Badge>Sin turnos libres</Badge>
                          ) : (
                            <span className="inline-flex items-center gap-1.5 rounded-full bg-info-soft px-2.5 py-0.5 text-xs font-medium text-info">
                              <Icon name="clock" size={14} />
                              <span>
                                Próximo turno: {formatearFechaCorta(lab.proximo_turno ?? '')}
                              </span>
                            </span>
                          )}
                        </p>
                        <div className="mt-auto">
                          <Button
                            aria-label={`Elegir horario en ${lab.nombre}`}
                            disabled={sinTurnos}
                            disabledReason="Por ahora no tiene turnos libres: probá con otro laboratorio."
                            onClick={() => elegirLaboratorio(lab)}
                          >
                            Elegir horario
                          </Button>
                        </div>
                      </li>
                    )
                  })}
                </ul>
              )}

              {coinciden.length > visibles.length && (
                <div className="flex justify-center">
                  <Button variant="secondary" onClick={() => setLimite((n) => n + PAGINA)}>
                    Ver más laboratorios ({coinciden.length - visibles.length} restantes)
                  </Button>
                </div>
              )}
            </div>
          )}

          {paso === 1 && laboratorio && (
            <div className="space-y-4">
              <h2
                ref={titulo}
                tabIndex={-1}
                className="text-subtitle font-semibold text-ink outline-none"
              >
                Turnos de {laboratorio.nombre}
              </h2>
              <p className="text-sm text-muted">
                {laboratorio.direccion} · {laboratorio.provincia}
              </p>
              <div className="max-w-xs">
                <TextField
                  label="Día"
                  type="date"
                  min={hoy}
                  max={sumarDias(hoy, HORIZONTE_DIAS)}
                  value={fecha}
                  onChange={(e) => {
                    setInicio(null)
                    setFecha(e.target.value)
                  }}
                />
              </div>
              {libres.isPending && (
                <div role="status" className="flex flex-wrap gap-2">
                  <span className="sr-only">Cargando turnos…</span>
                  {Array.from({ length: 6 }, (_, i) => (
                    <Skeleton key={i} className="h-11 w-20" />
                  ))}
                </div>
              )}
              {libres.isError && (
                <ErrorState onRetry={() => void libres.refetch()} retrying={libres.isFetching}>
                  {errorMessage(libres.error)}
                </ErrorState>
              )}
              {libres.data?.motivo && <p className="text-sm text-muted">{libres.data.motivo}</p>}
              <ul className="flex flex-wrap gap-2">
                {libres.data?.turnos.map((turno) => {
                  const pasado = yaPaso(turno)
                  const elegido = inicio === turno
                  return (
                    <li key={turno} className="flex items-center gap-2">
                      <Button
                        variant={elegido ? 'primary' : 'secondary'}
                        aria-pressed={elegido}
                        disabled={pasado}
                        className={
                          elegido ? 'ring-2 ring-brand ring-offset-2 ring-offset-panel' : ''
                        }
                        onClick={() => {
                          reservar.reset()
                          setInicio(turno)
                        }}
                      >
                        {elegido && <span aria-hidden="true">✓</span>}
                        {formatearHora(turno)}
                      </Button>
                      {pasado && <Badge>Pasó</Badge>}
                    </li>
                  )
                })}
              </ul>
              <div className="flex flex-wrap items-start gap-3">
                <Button variant="secondary" onClick={() => setPaso(0)}>
                  Cambiar de laboratorio
                </Button>
                <div>
                  {reservar.isError && (
                    <Alert kind="error" className="mb-3">
                      {errorMessage(reservar.error)}
                    </Alert>
                  )}
                  <Button
                    disabled={inicio === null}
                    disabledReason={motivoDeshabilitado}
                    onClick={() => setPaso(2)}
                  >
                    Continuar
                  </Button>
                </div>
              </div>
            </div>
          )}

          {paso === 2 && laboratorio && inicio && (
            <div className="space-y-4">
              <h2
                ref={titulo}
                tabIndex={-1}
                className="text-subtitle font-semibold text-ink outline-none"
              >
                Confirmá tu turno
              </h2>
              <dl className="grid max-w-xl grid-cols-[auto_1fr] gap-x-6 gap-y-2 rounded-card border border-hair bg-panel p-4 text-sm shadow-card">
                <dt className="text-muted">Estudio</dt>
                <dd className="text-ink">Estudio {estudio}</dd>
                <dt className="text-muted">Laboratorio</dt>
                <dd className="text-ink">{laboratorio.nombre}</dd>
                <dt className="text-muted">Dirección</dt>
                <dd className="text-ink">
                  {laboratorio.direccion} ({laboratorio.provincia})
                </dd>
                <dt className="text-muted">Día y hora</dt>
                <dd className="font-medium text-ink">{formatearFechaHora(inicio)}</dd>
              </dl>
              <p className="text-sm text-muted">
                Te vamos a mandar un recordatorio por mail. Vas a poder cancelar el turno, sin
                costo, desde Mis turnos.
              </p>
              <div className="flex flex-wrap gap-3">
                <Button
                  variant="secondary"
                  disabled={reservar.isPending}
                  onClick={() => setPaso(1)}
                >
                  Volver
                </Button>
                <Button
                  loading={reservar.isPending}
                  onClick={() => reservar.mutate({ estudio, laboratorio: laboratorio.id, inicio })}
                >
                  Confirmar el turno
                </Button>
              </div>
            </div>
          )}
        </div>
      )}
    </PageContainer>
  )
}
