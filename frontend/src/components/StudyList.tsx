import type { UseQueryResult } from '@tanstack/react-query'
import { useState } from 'react'
import { useSearchParams, Link } from 'react-router-dom'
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

/** Format a date using the Argentine locale. */
function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString('es-AR')
}

/** One list row, with the button that opens and closes the state history. */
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

/** Display the studies available to the authenticated user. */
export function StudyList({ query, emptyMessage }: Props) {
  const [searchParams] = useSearchParams()

  const requestedStudy = searchParams.get('study_id')
  const requestedStudyId = Number(requestedStudy)

  const hasRequestedStudy = requestedStudy !== null

  if (query.isPending) return <LoadingBlock />

  if (query.isError) {
    return <Alert kind="error">{query.error.message}</Alert>
  }

  const selectedStudy = hasRequestedStudy
    ? query.data.find((study) => study.id === requestedStudyId)
    : undefined

  const visibleStudies = hasRequestedStudy ? (selectedStudy ? [selectedStudy] : []) : query.data

  return (
    <div className="space-y-4">
      {hasRequestedStudy && (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <span className="text-sm text-muted">Estudio seleccionado desde un enlace</span>

          <Link to="." className="text-sm font-medium text-brand-strong underline">
            Ver todos mis estudios
          </Link>
        </div>
      )}

      {hasRequestedStudy && !selectedStudy && (
        <Alert kind="error">El estudio solicitado no está disponible.</Alert>
      )}

      {!hasRequestedStudy && visibleStudies.length === 0 && <EmptyState>{emptyMessage}</EmptyState>}

      <ul className="space-y-3">
        {visibleStudies.map((study) => (
          <li key={study.id}>
            <StudyItem study={study} />
          </li>
        ))}
      </ul>
    </div>
  )
}
