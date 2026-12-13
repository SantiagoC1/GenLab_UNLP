import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Alert } from '../../../components/Alert'
import { ErrorState } from '../../../components/ErrorState'
import { Button } from '../../../components/Button'
import { api, errorMessage, json } from '../../../lib/api'
import { formatearFechaHora } from '../../../lib/turnos'
import { LoadingRows } from '../../../components/Skeleton'

interface Agenda {
  turno_id: number
  estudio_id: number
  paciente: string
  laboratorio: string
  inicio: string
  ya_paso: boolean
  inasistencias: number
}

interface Inasistencia {
  turno: { id: number }
  inasistencias: number
  limite: number
  limite_alcanzado: boolean
  paciente_avisado: boolean
}

interface MuestraRecibida {
  estudio_id: number
  estado: string
  volumen_ml: number
  listo_para_retirar: boolean
}

const AGENDA_KEY = ['turnos', 'agenda']

/**
 * Simula al laboratorio de extracción, que no opera en la plataforma (M10-RF4): informa lo que
 * pasó con cada turno. Puede avisar que el paciente no asistió (escenario 23) o mandar el mensaje
 * del bot de Telegram con el estudio y el volumen de la muestra (escenario 24).
 */
export default function LaboratorioExtraccionSimulador() {
  const queryClient = useQueryClient()
  const [volumenes, setVolumenes] = useState<Record<number, string>>({})

  const agenda = useQuery({
    queryKey: AGENDA_KEY,
    queryFn: () => api<Agenda[]>('/turnos/agenda'),
  })

  const inasistencia = useMutation({
    mutationFn: (turno: number) =>
      api<Inasistencia>(`/turnos/${turno}/inasistencia`, { method: 'POST' }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['turnos'] }),
  })

  const muestra = useMutation({
    mutationFn: (datos: { estudio: number; volumen: number }) =>
      api<MuestraRecibida>('/turnos/notificaciones-muestra', {
        method: 'POST',
        ...json({ estudio_id: datos.estudio, volumen_ml: datos.volumen }),
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['turnos'] }),
  })

  function limpiar() {
    inasistencia.reset()
    muestra.reset()
  }

  return (
    <section aria-labelledby="simulador-laboratorio">
      <h2 id="simulador-laboratorio" className="text-lg font-semibold text-ink">
        Laboratorio de extracción
      </h2>
      <p className="mt-1 text-sm text-muted">
        Turnos programados de los laboratorios de extracción. El laboratorio no opera en la
        plataforma: acá se informa lo que ocurrió con cada turno.
      </p>

      <div className="mt-4 space-y-3">
        {agenda.isPending && <LoadingRows rows={3} label="Cargando…" />}
        {agenda.isError && (
          <ErrorState onRetry={() => void agenda.refetch()} retrying={agenda.isFetching}>
            {errorMessage(agenda.error)}
          </ErrorState>
        )}
        {inasistencia.isError && <Alert kind="error">{inasistencia.error.message}</Alert>}
        {muestra.isError && <Alert kind="error">{muestra.error.message}</Alert>}
        {inasistencia.isSuccess && (
          <Alert kind="success">
            Inasistencia registrada: el paciente acumula {inasistencia.data.inasistencias} de{' '}
            {inasistencia.data.limite}.
            {inasistencia.data.limite_alcanzado && ' Llegó al límite de inasistencias.'}
            {inasistencia.data.paciente_avisado
              ? ' Se le avisó al paciente.'
              : ' No se pudo avisar al paciente.'}
          </Alert>
        )}
        {muestra.isSuccess && (
          <Alert kind="success">
            Notificación recibida: estudio {muestra.data.estudio_id}, {muestra.data.volumen_ml} ml.{' '}
            El estudio pasó a Listo para retirar.
          </Alert>
        )}
      </div>

      {agenda.data?.length === 0 && (
        <p className="mt-3 text-sm text-muted">No hay turnos programados.</p>
      )}
      <ul className="mt-3 divide-y divide-hair rounded-lg border border-hair empty:hidden">
        {agenda.data?.map((turno) => {
          const volumen = Number(volumenes[turno.turno_id])
          const volumenValido = volumenes[turno.turno_id] !== undefined && volumen > 0
          return (
            <li key={turno.turno_id} className="space-y-3 p-3 text-sm">
              <div>
                <p className="font-medium text-ink">
                  {turno.paciente} · estudio {turno.estudio_id}
                </p>
                <p className="text-muted">
                  {formatearFechaHora(turno.inicio)} · {turno.laboratorio}
                </p>
                {turno.inasistencias > 0 && (
                  <p className="text-muted">Inasistencias previas: {turno.inasistencias}</p>
                )}
              </div>

              <div className="flex flex-wrap items-end gap-3">
                <div>
                  <label
                    htmlFor={`volumen-${turno.turno_id}`}
                    className="block text-xs font-medium text-ink"
                  >
                    Volumen de la muestra (ml)
                  </label>
                  <input
                    id={`volumen-${turno.turno_id}`}
                    type="number"
                    min={0}
                    step={0.1}
                    value={volumenes[turno.turno_id] ?? ''}
                    onChange={(e) =>
                      setVolumenes((actuales) => ({
                        ...actuales,
                        [turno.turno_id]: e.target.value,
                      }))
                    }
                    className="mt-1 w-28 rounded-md border border-line px-2 py-1.5 text-sm"
                  />
                </div>
                <Button
                  disabled={!volumenValido}
                  loading={muestra.isPending && muestra.variables?.estudio === turno.estudio_id}
                  onClick={() => {
                    limpiar()
                    muestra.mutate({ estudio: turno.estudio_id, volumen })
                  }}
                >
                  Enviar mensaje de Telegram
                </Button>
                <Button
                  variant="secondary"
                  disabled={!turno.ya_paso}
                  title={turno.ya_paso ? undefined : 'El horario del turno todavía no pasó'}
                  loading={inasistencia.isPending && inasistencia.variables === turno.turno_id}
                  onClick={() => {
                    limpiar()
                    inasistencia.mutate(turno.turno_id)
                  }}
                >
                  Registrar inasistencia
                </Button>
              </div>
              {volumenValido && (
                <p className="text-xs text-muted">
                  Mensaje del bot: «Muestra tomada · estudio {turno.estudio_id} · {volumen} ml»
                </p>
              )}
            </li>
          )
        })}
      </ul>
    </section>
  )
}
