import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { Alert } from '../../components/Alert'
import { PageContainer } from '../../components/PageContainer'
import {
  HomeSection,
  PageHeader,
  QuickLinks,
  StatusBadge,
  WorkQueue,
  type WorkQueueItem,
} from '../../components/ui'
import { api, errorMessage } from '../../lib/api'
import { plural, useLatestNotices, useUnreadCount } from '../../lib/home'
import { useMisEstudios, type EstudioDelPaciente } from '../../lib/presupuesto'
import { MIS_TURNOS_KEY, formatearFechaHora, yaPaso, type Turno } from '../../lib/turnos'

/** What the patient has to do next with a study, from where it is in its life. */
function nextStep(
  study: EstudioDelPaciente,
): WorkQueueItem['action'] | { label: null; hint: string } {
  const cobertura = study.cobertura
  switch (study.estado) {
    case 'Creado':
      if (study.importe_usd === null)
        return { label: null, hint: 'Esperando el presupuesto del laboratorio.' }
      if (cobertura?.estado === 'Pendiente')
        return { label: null, hint: 'Esperando la respuesta de tu obra social.' }
      if (cobertura?.estado === 'Rechazado')
        return { label: 'Ver opciones', to: '/paciente/demanda' }
      return { label: 'Pagar o elegir cobertura', to: '/paciente/pago' }
    case 'Rechazado':
      return { label: 'Ver opciones', to: '/paciente/demanda' }
    case 'Pagado':
    case 'Autorizado':
      return { label: 'Sacar turno', to: '/paciente/turno' }
    case 'TurnoSacado':
      return { label: 'Ver mi turno', to: '/paciente/turnos' }
    case 'ResultadoDisponible':
      return { label: 'Ver el resultado', to: '/paciente/resultado' }
    default:
      return { label: null, hint: 'Tu muestra está en proceso. Te avisamos cuando haya novedades.' }
  }
}

export default function InicioPantalla() {
  const studies = useMisEstudios()
  const turnos = useQuery({
    queryKey: MIS_TURNOS_KEY,
    queryFn: () => api<Turno[]>('/turnos/mis-turnos'),
  })
  const unread = useUnreadCount()
  const notices = useLatestNotices(3)

  const next = (turnos.data ?? [])
    .filter((t) => t.estado === 'Programado' && !yaPaso(t.inicio))
    .sort((a, b) => a.inicio.localeCompare(b.inicio))[0]

  const items: WorkQueueItem[] = (studies.data ?? []).map((study) => {
    const step = nextStep(study)
    return {
      id: study.id,
      title: `Estudio ${study.id}`,
      meta: step && 'hint' in step ? step.hint : undefined,
      status: <StatusBadge kind="estudio" status={study.estado} />,
      action:
        step && step.label
          ? { label: step.label, to: step.to, ariaLabel: `${step.label}: estudio ${study.id}` }
          : undefined,
    }
  })

  return (
    <PageContainer>
      <PageHeader title="Inicio" description="Lo que tenés que hacer con tus estudios." />

      {unread.data && unread.data.count > 0 && (
        <Alert kind="info">
          Tenés {plural(unread.data.count, 'aviso sin leer', 'avisos sin leer')}.{' '}
          <Link to="/avisos" className="font-medium underline">
            Ver avisos
          </Link>
        </Alert>
      )}

      <HomeSection title="Mis estudios y el próximo paso">
        <WorkQueue
          label="Mis estudios"
          items={items}
          loading={studies.isPending}
          error={studies.isError ? errorMessage(studies.error) : null}
          onRetry={() => void studies.refetch()}
          empty="Todavía no tenés estudios"
          emptyDescription="Cuando tu médico pida un estudio, lo vas a ver acá."
        />
      </HomeSection>

      <HomeSection
        title="Próximo turno"
        aside={
          <Link to="/paciente/turnos" className="text-sm font-medium text-brand-strong underline">
            Ver mis turnos
          </Link>
        }
      >
        <WorkQueue
          label="Próximo turno"
          items={
            next
              ? [
                  {
                    id: next.id,
                    title: formatearFechaHora(next.inicio),
                    meta: `${next.laboratorio.nombre} · ${next.laboratorio.direccion}`,
                    status: <StatusBadge kind="turno" status={next.estado} />,
                    action: { label: 'Orden y consentimiento', to: '/paciente/documentos' },
                  },
                ]
              : []
          }
          loading={turnos.isPending}
          error={turnos.isError ? errorMessage(turnos.error) : null}
          onRetry={() => void turnos.refetch()}
          empty="No tenés un turno programado"
          emptyDescription="Cuando un estudio esté pagado o autorizado vas a poder sacar uno."
        />
      </HomeSection>

      {notices.data && notices.data.length > 0 && (
        <HomeSection
          title="Últimos avisos"
          aside={
            <Link to="/avisos" className="text-sm font-medium text-brand-strong underline">
              Ver todos
            </Link>
          }
        >
          <WorkQueue
            label="Últimos avisos"
            items={notices.data.map((n) => ({
              id: n.id,
              title: n.message,
              meta: formatearFechaHora(n.created_at),
              status: n.is_read ? undefined : (
                <span className="text-xs font-semibold text-warn">Sin leer</span>
              ),
            }))}
            empty="No tenés avisos"
          />
        </HomeSection>
      )}

      <HomeSection title="Accesos directos">
        <QuickLinks
          items={[
            { to: '/paciente/estudios', label: 'Mis estudios', icon: 'clipboard' },
            { to: '/paciente/turno', label: 'Sacar un turno', icon: 'calendar' },
            { to: '/paciente/historia-clinica', label: 'Mi historia clínica', icon: 'activity' },
          ]}
        />
      </HomeSection>
    </PageContainer>
  )
}
