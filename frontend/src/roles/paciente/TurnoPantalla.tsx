import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Alert } from '../../components/Alert'
import { ErrorState } from '../../components/ErrorState'
import { Badge } from '../../components/Badge'
import { Button } from '../../components/Button'
import { MapaLaboratorios } from '../../components/MapaLaboratorios'
import { SelectField } from '../../components/SelectField'
import { TextField } from '../../components/TextField'
import { api, ApiError, json, errorMessage } from '../../lib/api'
import {
  HORIZONTE_DIAS,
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
import { LoadingRows } from '../../components/Skeleton'
import { PageHeader } from '../../components/PageHeader'

interface TurnosLibres {
  laboratorio_id: number
  fecha: string
  turnos: string[]
  motivo: string | null
}

function taken(error: unknown): boolean {
  return error instanceof ApiError && error.code === 'turno_ocupado'
}

export default function TurnoPantalla() {
  const queryClient = useQueryClient()
  const hoy = hoyEnArgentina()
  const [estudioId, setEstudioId] = useState<number | null>(null)
  const [provincia, setProvincia] = useState('')
  const [laboratorio, setLaboratorio] = useState<Laboratorio | null>(null)
  const [fecha, setFecha] = useState(hoy)
  const [inicio, setInicio] = useState<string | null>(null)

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
      // M6-RF5: if someone took the appointment first, show the free ones again.
      setInicio(null)
      if (taken(error)) {
        return queryClient.invalidateQueries({ queryKey: ['turnos', 'libres'] })
      }
    },
  })

  const estudio = habilitados.data?.some((h) => h.estudio_id === estudioId)
    ? estudioId
    : (habilitados.data?.[0]?.estudio_id ?? null)
  const provincias = [...new Set((laboratorios.data ?? []).map((l) => l.provincia))].sort()
  const visibles = (laboratorios.data ?? []).filter((l) => !provincia || l.provincia === provincia)

  const mostrarMapa = laboratorios.isSuccess && laboratorios.data.length > 0
  const motivoDeshabilitado =
    reservar.isError && taken(reservar.error)
      ? 'Ese horario ya no está disponible: elegí otro de la lista.'
      : 'Elegí un horario para reservar el turno.'

  const remuestreo = habilitados.data?.find((h) => h.estudio_id === estudio)?.remuestreo_motivo

  function elegirLaboratorio(lab: Laboratorio) {
    reservar.reset()
    setInicio(null)
    setLaboratorio(lab)
  }

  return (
    <section>
      <PageHeader title="Sacar turno de extracción" reference="Escenario 20 · M6-RF1 a RF5" />

      <div className="mt-4 space-y-3">
        {habilitados.isError && (
          <ErrorState onRetry={() => void habilitados.refetch()} retrying={habilitados.isFetching}>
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
        {reservar.isSuccess && (
          <Alert kind="success">
            Turno reservado en {reservar.data.laboratorio.nombre} para el{' '}
            {formatearFechaHora(reservar.data.inicio)}. Te vamos a mandar un recordatorio por mail.
            Tu orden de extracción y el consentimiento informado ya están en{' '}
            <Link to="../documentos" className="font-medium underline">
              Documentos
            </Link>
            .
          </Alert>
        )}
      </div>

      {habilitados.data && habilitados.data.length === 0 && !reservar.isSuccess && (
        <p className="mt-4 text-sm text-muted">
          No tenés estudios habilitados para sacar turno. Un estudio puede sacar turno cuando está
          Pagado o Autorizado.
        </p>
      )}

      {remuestreo && (
        <div className="mt-4">
          <Alert kind="info">
            Hace falta una nueva muestra: {describirRemuestreo(remuestreo)}. Es el mismo estudio y
            no tiene costo: elegí un nuevo turno de extracción.
          </Alert>
        </div>
      )}

      {estudio !== null && (
        <div className="mt-6 grid gap-6 lg:grid-cols-[minmax(0,20rem)_1fr]">
          <div className="space-y-4">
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
              onChange={(e) => setProvincia(e.target.value)}
            >
              <option value="">Todo el país</option>
              {provincias.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </SelectField>
            {/* Only where it fits (lg and up) and only if there is something to show: when the
                request fails the ErrorState above already says so, and no empty box is left. */}
            {mostrarMapa && (
              <div className="hidden lg:block">
                <MapaLaboratorios
                  laboratorios={visibles}
                  seleccionado={laboratorio?.id ?? null}
                  onElegir={elegirLaboratorio}
                />
              </div>
            )}
          </div>

          <div className="space-y-4">
            <div>
              <h2 className="font-medium text-ink">Laboratorios de extracción</h2>
              {laboratorios.isPending && <LoadingRows rows={3} label="Cargando…" />}
              <ul className="mt-2 max-h-64 divide-y divide-hair overflow-y-auto rounded-lg border border-hair">
                {visibles.map((lab) => (
                  <li key={lab.id}>
                    <button
                      type="button"
                      aria-pressed={laboratorio?.id === lab.id}
                      onClick={() => elegirLaboratorio(lab)}
                      className="block w-full p-3 text-left text-sm hover:bg-panel-2 aria-pressed:bg-panel-2"
                    >
                      <span className="font-medium">{lab.nombre}</span>
                      <span className="block text-muted">
                        {lab.direccion}
                        {lab.proximo_turno
                          ? ` · Próximo turno: ${formatearFechaHora(lab.proximo_turno)}`
                          : ' · Sin turnos libres'}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            </div>

            {laboratorio && (
              <div className="space-y-3">
                <h2 className="font-medium text-ink">Turnos de {laboratorio.nombre}</h2>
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
                {libres.isPending && <LoadingRows rows={3} label="Cargando turnos…" />}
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
                {reservar.isError && <Alert kind="error">{errorMessage(reservar.error)}</Alert>}
                <Button
                  loading={reservar.isPending}
                  disabled={inicio === null}
                  disabledReason={motivoDeshabilitado}
                  onClick={() =>
                    inicio && reservar.mutate({ estudio, laboratorio: laboratorio.id, inicio })
                  }
                >
                  Reservar el turno
                </Button>
              </div>
            )}
          </div>
        </div>
      )}
    </section>
  )
}
