import { useState } from 'react'
import { EmptyState } from '../../components/EmptyState'
import { ErrorState } from '../../components/ErrorState'
import { PageContainer } from '../../components/PageContainer'
import { PageHeader } from '../../components/PageHeader'
import { SelectField } from '../../components/SelectField'
import { LoadingBlock } from '../../components/Skeleton'
import { TD_CLASS, TH_CLASS, Table } from '../../components/Table'
import { TextField } from '../../components/TextField'
import { formatDateTime } from '../../components/ui'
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

/** La tabla de modificaciones, o el estado de carga, de error o vacío. */
function AuditTable({ query }: { query: ReturnType<typeof useAuditEntries> }) {
  if (query.isPending) return <LoadingBlock />
  if (query.isError) {
    return <ErrorState onRetry={() => void query.refetch()}>{query.error.message}</ErrorState>
  }
  if (query.data.length === 0) return <EmptyState>Todavía no hay modificaciones.</EmptyState>

  return (
    <Table caption="Modificaciones registradas">
      <thead>
        <tr>
          <th scope="col" className={TH_CLASS}>
            Fecha
          </th>
          <th scope="col" className={TH_CLASS}>
            Usuario
          </th>
          <th scope="col" className={TH_CLASS}>
            Tipo
          </th>
          <th scope="col" className={TH_CLASS}>
            Acción
          </th>
          <th scope="col" className={TH_CLASS}>
            Qué cambió
          </th>
        </tr>
      </thead>
      <tbody>
        {query.data.map((entry: AuditEntry) => (
          <tr key={entry.id}>
            <td className={TD_CLASS}>{formatDateTime(entry.changed_at)}</td>
            <td className={TD_CLASS}>{entry.changed_by_name ?? '—'}</td>
            <td className={TD_CLASS}>{ENTITY_LABELS[entry.entity] ?? entry.entity}</td>
            <td className={TD_CLASS}>{ACTION_LABELS[entry.action] ?? entry.action}</td>
            <td className={TD_CLASS}>{describeEntry(entry)}</td>
          </tr>
        ))}
      </tbody>
    </Table>
  )
}
