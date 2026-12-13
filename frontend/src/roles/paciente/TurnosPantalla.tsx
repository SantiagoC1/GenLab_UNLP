import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Alert } from '../../components/Alert'
import { Badge } from '../../components/Badge'
import { Button } from '../../components/Button'
import { PageContainer } from '../../components/PageContainer'
import {
  ConfirmDialog,
  DataTable,
  EmptyState,
  PageHeader,
  StatusBadge,
  type Column,
} from '../../components/ui'
import { api, errorMessage } from '../../lib/api'
import {
  HABILITADOS_KEY,
  LIMITE_INASISTENCIAS,
  MIS_TURNOS_KEY,
  describirRemuestreo,
  formatearFechaHora,
  type Habilitado,
  type Turno,
  yaPaso,
} from '../../lib/turnos'

interface Cancelacion {
  turno: Turno
  estudio_estado: string
}

export default function TurnosPantalla() {
  const queryClient = useQueryClient()
  // The appointment the person is asked about; it stays while the dialog closes.
  const [confirmando, setConfirmando] = useState<Turno | null>(null)
  const [preguntando, setPreguntando] = useState(false)

  const turnos = useQuery({
    queryKey: MIS_TURNOS_KEY,
    queryFn: () => api<Turno[]>('/turnos/mis-turnos'),
  })

  const habilitados = useQuery({
    queryKey: HABILITADOS_KEY,
    queryFn: () => api<Habilitado[]>('/turnos/habilitados'),
  })
  // M6-RF8: studies that missed an appointment and can book again.
  const reprogramables = (habilitados.data ?? []).filter(
    (h) => h.motivo === 'nueva_reserva' && h.inasistencias > 0 && !h.remuestreo_motivo,
  )

  const cancelar = useMutation({
    mutationFn: (turno: number) =>
      api<Cancelacion>(`/turnos/${turno}/cancelar`, { method: 'POST' }),
    onSuccess: () => {
      setPreguntando(false)
      return queryClient.invalidateQueries({ queryKey: ['turnos'] })
    },
    onError: () => setPreguntando(false),
  })

  const columns: Column<Turno>[] = [
    {
      id: 'estudio',
      header: 'Estudio',
      cell: (t) => `Estudio ${t.estudio_id}`,
      sortValue: (t) => t.estudio_id,
      primary: true,
    },
    {
      id: 'inicio',
      header: 'Fecha y hora',
      cell: (t) => formatearFechaHora(t.inicio),
      sortValue: (t) => t.inicio,
    },
    {
      id: 'laboratorio',
      header: 'Laboratorio',
      cell: (t) => (
        <>
          {t.laboratorio.nombre}
          <span className="block text-muted">{t.laboratorio.direccion}</span>
        </>
      ),
    },
    {
      id: 'estado',
      header: 'Estado',
      cell: (t) => (
        <span className="flex flex-wrap items-center gap-2">
          <StatusBadge kind="turno" status={t.estado} />
          {yaPaso(t.inicio) && <Badge>Pasó</Badge>}
        </span>
      ),
    },
    {
      id: 'acciones',
      header: 'Acciones',
      cell: (t) => {
        if (t.puede_cancelar) {
          return (
            <Button
              variant="secondary"
              className="min-h-11"
              onClick={() => {
                cancelar.reset()
                setConfirmando(t)
                setPreguntando(true)
              }}
            >
              Cancelar el turno
            </Button>
          )
        }
        if (t.estado === 'Programado') {
          return (
            <span className="block max-w-56 text-muted">
              El horario de este turno ya pasó, por eso no se puede cancelar.
            </span>
          )
        }
        return <span className="text-muted">—</span>
      },
    },
  ]

  return (
    <PageContainer>
      <PageHeader
        title="Mis turnos"
        description="Tus turnos de extracción: podés cancelarlos sin costo mientras no hayan pasado."
        primaryAction={
          turnos.data && turnos.data.length > 0 ? (
            <Link
              to="/paciente/turno"
              className="press inline-flex min-h-11 items-center justify-center rounded-control border border-transparent bg-brand-solid px-4 py-2 text-sm font-medium text-on-brand hover:bg-brand-hover"
            >
              Sacar un turno
            </Link>
          ) : undefined
        }
      />

      {(cancelar.isError || cancelar.isSuccess) && (
        <div>
          {cancelar.isError && <Alert kind="error">{errorMessage(cancelar.error)}</Alert>}
          {cancelar.isSuccess && (
            <Alert kind="success">
              Cancelaste el turno, sin costo. Tu estudio vuelve a estar habilitado para{' '}
              <Link to="/paciente/turno" className="font-medium underline">
                sacar un turno nuevo
              </Link>
              .
            </Alert>
          )}
        </div>
      )}

      {(habilitados.data ?? [])
        .filter((h) => h.remuestreo_motivo)
        .map((h) => (
          <Alert key={`remuestreo-${h.estudio_id}`} kind="info">
            Estudio {h.estudio_id}: hace falta una nueva muestra porque{' '}
            {describirRemuestreo(h.remuestreo_motivo ?? '')}. Es el mismo estudio y no tiene costo.{' '}
            <Link to="/paciente/turno" className="font-medium underline">
              Sacar un nuevo turno
            </Link>
          </Alert>
        ))}

      {reprogramables.map((h) => (
        <Alert key={h.estudio_id} kind="info">
          Estudio {h.estudio_id}: registramos {h.inasistencias}{' '}
          {h.inasistencias === 1 ? 'inasistencia' : 'inasistencias'}.{' '}
          {h.inasistencias >= LIMITE_INASISTENCIAS &&
            `Llegaste al límite de ${LIMITE_INASISTENCIAS} inasistencias; por ahora no se aplica ninguna restricción. `}
          <Link to="/paciente/turno" className="font-medium underline">
            Reprogramar el turno
          </Link>
        </Alert>
      ))}

      <DataTable
        caption="Mis turnos"
        columns={columns}
        rows={turnos.data ?? []}
        getRowId={(t) => t.id}
        defaultDensity="compact"
        loading={turnos.isPending}
        loadingRows={3}
        error={turnos.isError ? errorMessage(turnos.error) : null}
        onRetry={() => void turnos.refetch()}
        empty={
          <EmptyState
            icon="calendar"
            title="Todavía no sacaste ningún turno"
            description="Cuando tengas un estudio pagado o autorizado vas a poder elegir laboratorio, día y hora."
            action={
              <Link
                to="/paciente/turno"
                className="press inline-flex min-h-11 items-center justify-center rounded-control border border-line bg-panel px-4 py-2 text-sm font-medium text-ink hover:bg-panel-2"
              >
                Sacar un turno
              </Link>
            }
          />
        }
      />

      <ConfirmDialog
        open={preguntando}
        title="¿Cancelar este turno?"
        variant="destructive"
        confirmLabel="Sí, cancelar el turno"
        cancelLabel="No, conservarlo"
        loading={cancelar.isPending}
        onConfirm={() => confirmando && cancelar.mutate(confirmando.id)}
        onCancel={() => setPreguntando(false)}
      >
        {confirmando && (
          <p className="mb-2 font-medium text-ink">
            {formatearFechaHora(confirmando.inicio)} · {confirmando.laboratorio.nombre}
          </p>
        )}
        <p>No tiene costo y vas a poder sacar uno nuevo.</p>
      </ConfirmDialog>
    </PageContainer>
  )
}
