import { useState } from 'react'
import { EmptyState } from '../../components/EmptyState'
import { PageContainer } from '../../components/PageContainer'
import { PageHeader } from '../../components/PageHeader'
import { SelectField } from '../../components/SelectField'
import { TextField } from '../../components/TextField'
import { DataTable, formatDateTime, type Column } from '../../components/ui'
import {
  ACTION_LABELS,
  ENTITY_LABELS,
  describeEntry,
  useAuditEntries,
  type AuditEntry,
} from '../../lib/audit'

/**
 * Las últimas modificaciones de pacientes, familiares, historias clínicas y estudios, con la
 * fecha, quién las hizo y qué cambió. Solo la ve el administrador general.
 */
export default function AuditoriaPantalla() {
  const [entity, setEntity] = useState('')
  const [entityId, setEntityId] = useState('')
  const entries = useAuditEntries(entity, entityId.trim())

  return (
    <PageContainer>
      <PageHeader
        title="Auditoría"
        description="Las últimas modificaciones de pacientes, familiares, historias clínicas y estudios."
      />
      <div className="mb-4 grid max-w-xl gap-4 sm:grid-cols-2">
        <SelectField label="Tipo" value={entity} onChange={(e) => setEntity(e.target.value)}>
          <option value="">Todos</option>
          {Object.entries(ENTITY_LABELS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </SelectField>
        <TextField
          label="Número"
          hint="Por ejemplo, el número de un estudio."
          inputMode="numeric"
          value={entityId}
          onChange={(e) => setEntityId(e.target.value)}
        />
      </div>
      <AuditTable query={entries} />
    </PageContainer>
  )
}

const COLUMNS: Column<AuditEntry>[] = [
  {
    id: 'fecha',
    header: 'Fecha',
    cell: (e) => formatDateTime(e.changed_at),
    sortValue: (e) => e.changed_at,
    primary: true,
  },
  {
    id: 'usuario',
    header: 'Usuario',
    cell: (e) => e.changed_by_name ?? '—',
    sortValue: (e) => e.changed_by_name ?? '',
  },
  {
    id: 'tipo',
    header: 'Tipo',
    cell: (e) => ENTITY_LABELS[e.entity] ?? e.entity,
    sortValue: (e) => ENTITY_LABELS[e.entity] ?? e.entity,
  },
  {
    id: 'accion',
    header: 'Acción',
    cell: (e) => ACTION_LABELS[e.action] ?? e.action,
  },
  { id: 'cambio', header: 'Qué cambió', cell: (e) => describeEntry(e) },
]

/** La tabla de modificaciones, con su estado de carga, de error o vacío. */
function AuditTable({ query }: { query: ReturnType<typeof useAuditEntries> }) {
  return (
    <DataTable
      caption="Modificaciones registradas"
      columns={COLUMNS}
      rows={query.data ?? []}
      getRowId={(e) => e.id}
      defaultDensity="compact"
      maxHeightClass="max-h-[70vh]"
      loading={query.isPending}
      error={query.isError ? query.error.message : null}
      onRetry={() => void query.refetch()}
      empty={<EmptyState>Todavía no hay modificaciones.</EmptyState>}
    />
  )
}
