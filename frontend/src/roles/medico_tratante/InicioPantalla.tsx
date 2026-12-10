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
import { errorMessage } from '../../lib/api'
import { plural, useUnreadCount } from '../../lib/home'
import { useDoctorStudies, type StudyListItem } from '../../lib/studies'

const RECENT = 5

function date(iso: string): string {
  return new Date(iso).toLocaleDateString('es-AR')
}

function row(study: StudyListItem, action?: WorkQueueItem['action']): WorkQueueItem {
  return {
    id: study.id,
    title: `Estudio ${study.id} · ${study.patient_name}`,
    meta: `DNI ${study.patient_dni} · Pedido el ${date(study.created_at)}`,
    status: <StatusBadge kind="estudio" status={study.state} />,
    action,
  }
}

export default function InicioPantalla() {
  const studies = useDoctorStudies()
  const unread = useUnreadCount()

  const all = studies.data ?? []
  const withResult = all.filter((s) => s.state === 'ResultadoDisponible')
  const recent = [...all]
    .filter((s) => s.state !== 'ResultadoDisponible')
    .sort((a, b) => b.created_at.localeCompare(a.created_at))
    .slice(0, RECENT)
  const error = studies.isError ? errorMessage(studies.error) : null

  return (
    <PageContainer>
      <PageHeader title="Inicio" description="Tus estudios y lo que está listo para revisar." />

      {unread.data && unread.data.count > 0 && (
        <Alert kind="info">
          Tenés {plural(unread.data.count, 'aviso sin leer', 'avisos sin leer')}.{' '}
          <Link to="/avisos" className="font-medium underline">
            Ver avisos
          </Link>
        </Alert>
      )}

      <HomeSection title="Resultados listos">
        <WorkQueue
          label="Resultados listos"
          items={withResult.map((s) =>
            row(s, {
              label: 'Ver el resultado',
              to: `/medico_tratante/resultado?study_id=${s.id}`,
              ariaLabel: `Ver el resultado del estudio ${s.id}`,
            }),
          )}
          loading={studies.isPending}
          error={error}
          onRetry={() => void studies.refetch()}
          empty="No hay resultados nuevos"
          emptyDescription="Cuando un estudio tenga resultado, lo vas a ver acá y podés pedir un reanálisis."
        />
      </HomeSection>

      <HomeSection
        title="Estudios recientes"
        aside={
          <Link
            to="/medico_tratante/estudios"
            className="text-sm font-medium text-brand-strong underline"
          >
            Ver todos
          </Link>
        }
      >
        <WorkQueue
          label="Estudios recientes"
          items={recent.map((s) => row(s))}
          loading={studies.isPending}
          error={error}
          onRetry={() => void studies.refetch()}
          empty="Todavía no pediste ningún estudio"
          emptyDescription="Empezá dando de alta a un paciente."
        />
      </HomeSection>

      <HomeSection title="Accesos directos">
        <QuickLinks
          items={[
            {
              to: '/medico_tratante/alta-paciente',
              label: 'Dar de alta a un paciente',
              icon: 'userPlus',
            },
            { to: '/medico_tratante/alta-estudio', label: 'Solicitar un estudio', icon: 'flask' },
            { to: '/medico_tratante/reanalisis', label: 'Pedir un reanálisis', icon: 'refresh' },
          ]}
        />
      </HomeSection>
    </PageContainer>
  )
}
