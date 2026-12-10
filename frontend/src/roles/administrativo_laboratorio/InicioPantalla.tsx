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
  WorkQueueSummary,
} from '../../components/ui'
import { errorMessage } from '../../lib/api'
import { plural, usePendingAuthorizations, usePendingBudgets, useUnreadCount } from '../../lib/home'
import { getBatches } from '../../lib/logistics'
import { useEstudiosRemuestreables } from '../../lib/remuestreo'

const SHOWN = 5

export default function InicioPantalla() {
  const budgets = usePendingBudgets()
  const authorizations = usePendingAuthorizations()
  const batches = useQuery({
    queryKey: ['logistics', 'lotes', 'inicio'],
    queryFn: () => getBatches(),
  })
  const resampling = useEstudiosRemuestreables()
  const unread = useUnreadCount()

  const openBatches = (batches.data ?? []).filter((b) => b.state === 'Abierto')
  const resamplingPending = (resampling.data ?? []).filter((e) => e.remuestreo_pendiente)
  const count = (q: { isSuccess: boolean }, n: number) => (q.isSuccess ? n : undefined)

  return (
    <PageContainer>
      <PageHeader title="Inicio" description="Lo que está pendiente en el laboratorio." />

      {unread.data && unread.data.count > 0 && (
        <Alert kind="info">
          Tenés {plural(unread.data.count, 'aviso sin leer', 'avisos sin leer')}.{' '}
          <Link to="/avisos" className="font-medium underline">
            Ver avisos
          </Link>
        </Alert>
      )}

      <WorkQueueSummary
        label="Pendientes del laboratorio"
        items={[
          {
            id: 'budgets',
            label: 'Estudios sin presupuesto',
            count: count(budgets, budgets.data?.length ?? 0),
            loading: budgets.isPending,
            to: '/administrativo_laboratorio/presupuestos',
          },
          {
            id: 'authorizations',
            label: 'Autorizaciones por registrar',
            count: count(authorizations, authorizations.data?.length ?? 0),
            loading: authorizations.isPending,
            to: '/administrativo_laboratorio/autorizaciones',
          },
          {
            id: 'batches',
            label: 'Lotes abiertos',
            count: count(batches, openBatches.length),
            loading: batches.isPending,
            to: '/administrativo_laboratorio/lotes',
          },
          {
            id: 'resampling',
            label: 'Remuestreos pendientes',
            count: count(resampling, resamplingPending.length),
            loading: resampling.isPending,
            to: '/administrativo_laboratorio/remuestreo',
          },
        ]}
      />

      <HomeSection title="Estudios para emitir el presupuesto">
        <WorkQueue
          label="Estudios sin presupuesto"
          items={(budgets.data ?? []).slice(0, SHOWN).map((b) => ({
            id: b.id,
            title: `Estudio ${b.id} · ${b.paciente}`,
            meta: `${b.cantidad_genes} genes`,
            action: {
              label: 'Emitir',
              to: '/administrativo_laboratorio/presupuestos',
              ariaLabel: `Emitir el presupuesto del estudio ${b.id}`,
            },
          }))}
          loading={budgets.isPending}
          error={budgets.isError ? errorMessage(budgets.error) : null}
          onRetry={() => void budgets.refetch()}
          empty="No hay estudios sin presupuesto"
        />
      </HomeSection>

      <HomeSection title="Autorizaciones de obra social pendientes">
        <WorkQueue
          label="Autorizaciones pendientes"
          items={(authorizations.data ?? []).slice(0, SHOWN).map((a) => ({
            id: a.estudio_id,
            title: `Estudio ${a.estudio_id} · ${a.paciente}`,
            meta: `${a.obra_social}${a.con_demanda ? ' · con demanda' : ''}`,
            action: {
              label: 'Registrar',
              to: '/administrativo_laboratorio/autorizaciones',
              ariaLabel: `Registrar la respuesta del estudio ${a.estudio_id}`,
            },
          }))}
          loading={authorizations.isPending}
          error={authorizations.isError ? errorMessage(authorizations.error) : null}
          onRetry={() => void authorizations.refetch()}
          empty="No hay autorizaciones pendientes"
        />
      </HomeSection>

      <HomeSection title="Lotes abiertos">
        <WorkQueue
          label="Lotes abiertos"
          items={openBatches.slice(0, SHOWN).map((b) => ({
            id: b.id,
            title: `Lote #${b.id}`,
            meta: `${b.study_count} de 10 estudios${b.is_urgent ? ' · Pompe urgente' : ''}`,
            status: <StatusBadge kind="lote" status={b.state} />,
            action: { label: 'Ver lotes', to: '/administrativo_laboratorio/lotes' },
          }))}
          loading={batches.isPending}
          error={batches.isError ? errorMessage(batches.error) : null}
          onRetry={() => void batches.refetch()}
          empty="No hay lotes abiertos"
        />
      </HomeSection>

      <HomeSection title="Remuestreos pendientes">
        <WorkQueue
          label="Remuestreos pendientes"
          items={resamplingPending.slice(0, SHOWN).map((e) => ({
            id: e.estudio_id,
            title: `Estudio ${e.estudio_id} · ${e.paciente}`,
            meta: `DNI ${e.dni} · el paciente todavía no sacó el nuevo turno`,
            status: <StatusBadge kind="estudio" status={e.estado} />,
            action: { label: 'Ver remuestreos', to: '/administrativo_laboratorio/remuestreo' },
          }))}
          loading={resampling.isPending}
          error={resampling.isError ? errorMessage(resampling.error) : null}
          onRetry={() => void resampling.refetch()}
          empty="No hay remuestreos pendientes"
        />
      </HomeSection>

      <HomeSection title="Accesos directos">
        <QuickLinks
          items={[
            {
              to: '/administrativo_laboratorio/datos-crudos',
              label: 'Cargar datos crudos',
              icon: 'inbox',
            },
            {
              to: '/administrativo_laboratorio/retiro-fedex',
              label: 'Retiro de FedEx',
              icon: 'truck',
            },
            {
              to: '/administrativo_laboratorio/ubicacion-muestra',
              label: 'Ubicación de la muestra',
              icon: 'mapPin',
            },
          ]}
        />
      </HomeSection>
    </PageContainer>
  )
}
