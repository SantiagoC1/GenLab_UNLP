import { useQuery } from '@tanstack/react-query'
import { PageContainer } from '../../components/PageContainer'
import { HomeSection, PageHeader, QuickLinks, StatusBadge, WorkQueue } from '../../components/ui'
import { errorMessage } from '../../lib/api'
import {
  formatLogisticsDateTime,
  getDailyRoute,
  getDeliveryStatus,
  getOperationalDate,
  sortRouteStops,
} from '../../lib/logistics'

export default function InicioPantalla() {
  const date = getOperationalDate()
  const route = useQuery({
    queryKey: ['logistics', 'route', date, 'inicio'],
    queryFn: () => getDailyRoute(date),
    retry: false,
  })
  const delivery = useQuery({
    queryKey: ['logistics', 'delivery', date, 'inicio'],
    queryFn: () => getDeliveryStatus(date),
    retry: false,
  })

  const stops = sortRouteStops(route.data?.stops ?? [])
  const done = stops.filter((s) => s.picked_up_at).length
  const next = stops.find((s) => !s.picked_up_at)

  return (
    <PageContainer>
      <PageHeader
        title="Inicio"
        description={
          route.isSuccess && stops.length > 0
            ? `Retiros de hoy: ${done} de ${stops.length}.`
            : 'Tu orden del día.'
        }
      />

      <HomeSection title="Próximo laboratorio a visitar">
        <WorkQueue
          label="Próximo laboratorio"
          items={
            next
              ? [
                  {
                    id: next.laboratory_id,
                    title: `${next.position}. ${next.laboratory}`,
                    meta: `${next.address} · ${next.samples.length} muestras`,
                    status: <StatusBadge kind="recorrido" status="Pendiente" />,
                    action: { label: 'Registrar retiro', to: '/transportista/retiro-de-muestras' },
                  },
                ]
              : []
          }
          loading={route.isPending}
          error={route.isError ? errorMessage(route.error) : null}
          onRetry={() => void route.refetch()}
          empty={stops.length === 0 ? 'No tenés retiros para hoy' : 'Completaste todos los retiros'}
        />
      </HomeSection>

      <HomeSection title="Entrega al laboratorio central">
        <WorkQueue
          label="Entrega de las muestras"
          items={
            delivery.data && delivery.data.total_stops > 0
              ? [
                  {
                    id: 'delivery',
                    title: delivery.data.delivered_at ? 'Muestras entregadas' : 'Entrega pendiente',
                    meta: delivery.data.delivered_at
                      ? formatLogisticsDateTime(delivery.data.delivered_at)
                      : `${delivery.data.completed_stops} de ${delivery.data.total_stops} retiros completados`,
                    action: delivery.data.delivered_at
                      ? undefined
                      : { label: 'Ir a la entrega', to: '/transportista/entrega-de-muestras' },
                  },
                ]
              : []
          }
          loading={delivery.isPending}
          error={delivery.isError ? errorMessage(delivery.error) : null}
          onRetry={() => void delivery.refetch()}
          empty="No hay entrega para hoy"
        />
      </HomeSection>

      <HomeSection title="Accesos directos">
        <QuickLinks
          items={[
            { to: '/transportista/orden-del-dia', label: 'Orden del día', icon: 'mapPin' },
            { to: '/transportista/retiro-de-muestras', label: 'Retiro de muestras', icon: 'box' },
            {
              to: '/transportista/entrega-de-muestras',
              label: 'Entrega de muestras',
              icon: 'truck',
            },
          ]}
        />
      </HomeSection>
    </PageContainer>
  )
}
