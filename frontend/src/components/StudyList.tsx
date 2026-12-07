import type { UseQueryResult } from '@tanstack/react-query'
import { useState } from 'react'
import type { StudyListItem } from '../lib/studies'
import { STATE_LABELS } from '../lib/studies'
import { Alert } from './Alert'
import { Button } from './Button'
import { Card } from './Card'
import { EmptyState } from './EmptyState'
import { LoadingBlock } from './Skeleton'
import { StudyHistory } from './StudyHistory'

interface Props {
  query: UseQueryResult<StudyListItem[]>
  emptyMessage: string
}

/** Fecha corta en español, por ejemplo "20/11/2026". */
function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString('es-AR')
}

/** Una fila de la lista, con el botón que abre y cierra el historial de estados. */
function StudyItem({ study }: { study: StudyListItem }) {
  const [showHistory, setShowHistory] = useState(false)
  const historyId = `historial-estudio-${study.id}`

  return (
    <Card>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="font-medium text-ink">
            Estudio {study.id} · {study.patient_name}
          </h2>
          <p className="text-sm text-muted">DNI {study.patient_dni}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          {study.pompe_urgent && (
            <span className="rounded-control bg-error-soft px-2 py-1 text-sm font-medium text-error">
              Pompe urgente
            </span>
          )}
          <span className="rounded-control bg-brand-tint px-2 py-1 text-sm font-medium text-brand-strong">
            {STATE_LABELS[study.state] ?? study.state}
          </span>
        </div>
      </div>
      <dl className="mt-3 grid gap-2 text-sm sm:grid-cols-3">
        <div>
          <dt className="text-muted">Patologías</dt>
          <dd>{study.pathologies.join(', ')}</dd>
        </div>
        <div>
          <dt className="text-muted">Genes a analizar</dt>
          <dd>{study.gene_count}</dd>
        </div>
        <div>
          <dt className="text-muted">Pedido el</dt>
          <dd>{formatDate(study.created_at)}</dd>
        </div>
      </dl>
      <div className="mt-3">
        <Button
          variant="ghost"
          aria-expanded={showHistory}
          aria-controls={historyId}
          onClick={() => setShowHistory(!showHistory)}
        >
          {showHistory ? 'Ocultar historial' : 'Ver historial'}
        </Button>
      </div>
      {showHistory && (
        <div id={historyId} className="mt-3">
          <StudyHistory studyId={study.id} />
        </div>
      )}
    </Card>
  )
}

/**
 * Lista de estudios con su paciente, patologías y estado. La comparten
 * "Mis estudios" del médico y la del paciente: cambia solo la consulta.
 */
export function StudyList({ query, emptyMessage }: Props) {
  if (query.isPending) return <LoadingBlock />
  if (query.isError) return <Alert kind="error">{query.error.message}</Alert>
  if (query.data.length === 0) return <EmptyState>{emptyMessage}</EmptyState>

  return (
    <ul className="space-y-3">
      {query.data.map((study) => (
        <li key={study.id}>
          <StudyItem study={study} />
        </li>
      ))}
    </ul>
  )
}
