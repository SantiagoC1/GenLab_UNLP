import { Link } from 'react-router-dom'
import { PageContainer } from '../../components/PageContainer'
import {
  HomeSection,
  PageHeader,
  QuickLinks,
  WorkQueue,
  WorkQueueSummary,
} from '../../components/ui'
import { errorMessage } from '../../lib/api'
import {
  DEFAULT_DELAY_DAYS,
  formatUsd,
  stateLabel,
  useDashboard,
  type BottlenecksData,
  type PaymentDelaysData,
} from '../../lib/dashboard'

const SHOWN = 5

export default function InicioPantalla() {
  const delays = useDashboard<PaymentDelaysData>('retrasos-de-pago', {
    dias: String(DEFAULT_DELAY_DAYS),
  })
  const bottlenecks = useDashboard<BottlenecksData>('cuellos-de-botella', {})

  const overdue = delays.data?.overdue ?? []
  const pendingAuth = delays.data?.pending_authorizations ?? []
  const stuck = (bottlenecks.data?.stuck_now ?? []).filter((s) => s.total > 0)
  const number = (query: { isSuccess: boolean }, n: number) => (query.isSuccess ? n : undefined)

  return (
    <PageContainer>
      <PageHeader title="Inicio" description="Cómo viene el laboratorio y qué necesita atención." />

      <WorkQueueSummary
        label="Resumen del tablero"
        items={[
          {
            id: 'overdue',
            label: `Presupuestos sin pagar hace más de ${DEFAULT_DELAY_DAYS} días`,
            count: number(delays, overdue.length),
            loading: delays.isPending,
            to: '/gerente_medico/tablero',
          },
          {
            id: 'auth',
            label: 'Autorizaciones de obra social pendientes',
            count: number(delays, pendingAuth.length),
            loading: delays.isPending,
            to: '/gerente_medico/tablero',
          },
          {
            id: 'stuck',
            label: 'Estados con estudios detenidos',
            count: number(bottlenecks, stuck.length),
            loading: bottlenecks.isPending,
            to: '/gerente_medico/tablero',
          },
        ]}
      />

      <HomeSection
        title="Saldo sin cobrar"
        aside={
          <Link
            to="/gerente_medico/tablero"
            className="text-sm font-medium text-brand-strong underline"
          >
            Ver el tablero
          </Link>
        }
      >
        <WorkQueue
          label="Estudios con presupuesto sin pagar"
          items={overdue.slice(0, SHOWN).map((o) => ({
            id: o.study_id,
            title: `Estudio ${o.study_id} · ${o.patient}`,
            meta: `${o.days_waiting} días esperando el pago`,
            status: (
              <span className="font-medium tabular-nums text-ink">{formatUsd(o.balance_usd)}</span>
            ),
          }))}
          loading={delays.isPending}
          error={delays.isError ? errorMessage(delays.error) : null}
          onRetry={() => void delays.refetch()}
          empty="No hay presupuestos atrasados"
        />
      </HomeSection>

      <HomeSection title="Dónde se acumulan los estudios">
        <WorkQueue
          label="Estudios detenidos por estado"
          items={stuck.slice(0, SHOWN).map((s) => ({
            id: s.state,
            title: stateLabel(s.state),
            meta: `El más antiguo lleva ${s.oldest_days} días`,
            status: <span className="font-medium tabular-nums text-ink">{s.total}</span>,
          }))}
          loading={bottlenecks.isPending}
          error={bottlenecks.isError ? errorMessage(bottlenecks.error) : null}
          onRetry={() => void bottlenecks.refetch()}
          empty="No hay estudios detenidos"
        />
      </HomeSection>

      <HomeSection title="Accesos directos">
        <QuickLinks
          items={[
            { to: '/gerente_medico/generar-cupones', label: 'Generar cupones', icon: 'tag' },
            {
              to: '/gerente_medico/asignar-cupones-medicos',
              label: 'Asignar cupones a médicos',
              icon: 'users',
            },
            { to: '/gerente_medico/patologias', label: 'Patologías', icon: 'flask' },
          ]}
        />
      </HomeSection>
    </PageContainer>
  )
}
