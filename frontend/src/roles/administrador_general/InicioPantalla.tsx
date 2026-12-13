import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { PageContainer } from '../../components/PageContainer'
import { HomeSection, PageHeader, QuickLinks, StatusBadge, WorkQueue } from '../../components/ui'
import { errorMessage } from '../../lib/api'
import { listUsers } from '../../lib/access'
import { ACTION_LABELS, ENTITY_LABELS, describeEntry, useAuditEntries } from '../../lib/audit'
import { ETIQUETA_ROL } from '../roles'

const SHOWN = 5

export default function InicioPantalla() {
  const users = useQuery({ queryKey: ['users'], queryFn: listUsers })
  const audit = useAuditEntries('')

  const pending = (users.data ?? []).filter((u) => !u.approved && !u.blocked)

  return (
    <PageContainer>
      <PageHeader
        title="Inicio"
        description="Cuentas por aprobar y últimos movimientos del sistema."
      />

      <HomeSection
        title="Cuentas pendientes de aprobación"
        aside={
          <Link
            to="/administrador_general/alta-usuario"
            className="text-sm font-medium text-brand-strong underline"
          >
            Ver usuarios
          </Link>
        }
      >
        <WorkQueue
          label="Cuentas pendientes de aprobación"
          items={pending.slice(0, SHOWN).map((u) => ({
            id: u.id,
            title: `${u.last_name}, ${u.first_name}`,
            meta: `${u.email} · ${ETIQUETA_ROL[u.role]}`,
            status: <StatusBadge kind="usuario" status="Pendiente" />,
            action: {
              label: 'Revisar',
              to: '/administrador_general/alta-usuario',
              ariaLabel: `Revisar la cuenta de ${u.first_name} ${u.last_name}`,
            },
          }))}
          loading={users.isPending}
          error={users.isError ? errorMessage(users.error) : null}
          onRetry={() => void users.refetch()}
          empty="No hay cuentas por aprobar"
        />
      </HomeSection>

      <HomeSection
        title="Últimos movimientos"
        aside={
          <Link
            to="/administrador_general/auditoria"
            className="text-sm font-medium text-brand-strong underline"
          >
            Ver la auditoría
          </Link>
        }
      >
        <WorkQueue
          label="Últimos movimientos de auditoría"
          items={(audit.data ?? []).slice(0, SHOWN).map((e) => ({
            id: e.id,
            title: `${ACTION_LABELS[e.action] ?? e.action} · ${ENTITY_LABELS[e.entity] ?? e.entity}`,
            meta: `${describeEntry(e)} · ${e.changed_by_name ?? 'Sistema'} · ${new Date(e.changed_at).toLocaleString('es-AR')}`,
          }))}
          loading={audit.isPending}
          error={audit.isError ? errorMessage(audit.error) : null}
          onRetry={() => void audit.refetch()}
          empty="Todavía no hay movimientos"
        />
      </HomeSection>

      <HomeSection title="Accesos directos">
        <QuickLinks
          items={[
            {
              to: '/administrador_general/alta-usuario',
              label: 'Dar de alta un usuario',
              icon: 'userPlus',
            },
            { to: '/administrador_general/auditoria', label: 'Auditoría', icon: 'shield' },
            { to: '/administrador_general/tablero', label: 'Tablero', icon: 'chart' },
          ]}
        />
      </HomeSection>
    </PageContainer>
  )
}
