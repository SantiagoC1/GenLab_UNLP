import { useQuery } from '@tanstack/react-query'
import { PageContainer } from '../../components/PageContainer'
import {
  HomeSection,
  PageHeader,
  QuickLinks,
  StatusBadge,
  WorkQueue,
  WorkQueueSummary,
} from '../../components/ui'
import { errorMessage } from '../../lib/api'
import { listAssignedAnalyses, listAvailableStudies } from '../../lib/bioinformatics'

const SHOWN = 5

export default function InicioPantalla() {
  const available = useQuery({
    queryKey: ['bioinformatics', 'available-studies'],
    queryFn: listAvailableStudies,
  })
  const analyses = useQuery({
    queryKey: ['bioinformatics', 'assigned-analyses'],
    queryFn: listAssignedAnalyses,
  })

  const inProgress = (analyses.data ?? []).filter((a) => !a.finished_at)

  return (
    <PageContainer>
      <PageHeader title="Inicio" description="Estudios para tomar y análisis en curso." />

      <WorkQueueSummary
        label="Pendientes de bioinformática"
        items={[
          {
            id: 'available',
            label: 'Estudios disponibles',
            count: available.isSuccess ? available.data.length : undefined,
            loading: available.isPending,
            to: '/bioinformatico/estudios-disponibles',
          },
          {
            id: 'analyses',
            label: 'Análisis en curso',
            count: analyses.isSuccess ? inProgress.length : undefined,
            loading: analyses.isPending,
            to: '/bioinformatico/analisis',
          },
        ]}
      />

      <HomeSection title="Análisis en curso">
        <WorkQueue
          label="Análisis en curso"
          items={inProgress.slice(0, SHOWN).map((a) => ({
            id: a.id,
            title: `Estudio #${a.study_id} · Análisis #${a.id}`,
            meta: `Iniciado el ${new Date(a.started_at).toLocaleDateString('es-AR')}`,
            status: <StatusBadge kind="estudio" status="EnAnalisisPorUnBioinformatico" />,
            action: { label: 'Continuar', to: '/bioinformatico/analisis' },
          }))}
          loading={analyses.isPending}
          error={analyses.isError ? errorMessage(analyses.error) : null}
          onRetry={() => void analyses.refetch()}
          empty="No tenés análisis en curso"
        />
      </HomeSection>

      <HomeSection title="Estudios disponibles para tomar">
        <WorkQueue
          label="Estudios disponibles"
          items={(available.data ?? []).slice(0, SHOWN).map((s) => ({
            id: s.id,
            title: `Estudio #${s.id}${s.pompe_urgent ? ' · Pompe urgente' : ''}`,
            meta: `${s.genes.length} genes`,
            status: <StatusBadge kind="estudio" status={s.state} />,
            action: { label: 'Ver estudios', to: '/bioinformatico/estudios-disponibles' },
          }))}
          loading={available.isPending}
          error={available.isError ? errorMessage(available.error) : null}
          onRetry={() => void available.refetch()}
          empty="No hay estudios disponibles"
        />
      </HomeSection>

      <HomeSection title="Accesos directos">
        <QuickLinks
          items={[
            {
              to: '/bioinformatico/estudios-disponibles',
              label: 'Estudios disponibles',
              icon: 'inbox',
            },
            { to: '/bioinformatico/analisis', label: 'Registrar variantes', icon: 'flask' },
          ]}
        />
      </HomeSection>
    </PageContainer>
  )
}
