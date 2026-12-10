import type { UseQueryResult } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'
import { useSearchParams, Link } from 'react-router-dom'
import type { StudyListItem } from '../lib/studies'
import { Alert } from './Alert'
import { Badge } from './Badge'
import { Button } from './Button'
import { Card } from './Card'
import { EmptyState } from './EmptyState'
import { ErrorState } from './ErrorState'
import { LoadingBlock } from './Skeleton'
import { StudyHistory } from './StudyHistory'
import { StatusBadge } from './ui'

interface Props {
  query: UseQueryResult<StudyListItem[]>
  emptyMessage: string
  /** Algo extra en la fila de cada estudio (por ejemplo el comprobante del paciente). */
  renderExtra?: (study: StudyListItem) => ReactNode
}

/** Format a date using the Argentine locale. */
function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString('es-AR')
}

/** One list row, with the button that opens and closes the state history. */
function StudyItem({ study, extra }: { study: StudyListItem; extra?: ReactNode }) {
  const [showHistory, setShowHistory] = useState(false)
  const historyId = `historial-estudio-${study.id}`

  return (
    <Card className="p-3 sm:p-4">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <div className="min-w-0">
          <h2 className="font-medium text-ink">
            Estudio {study.id} · {study.patient_name}
          </h2>
          <p className="text-sm text-muted">
            DNI {study.patient_dni} · Pedido el {formatDate(study.created_at)}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {study.pompe_urgent && <Badge tone="error">Pompe urgente</Badge>}
          <StatusBadge kind="estudio" status={study.state} />
          <Button
            variant="ghost"
            aria-expanded={showHistory}
            aria-controls={historyId}
            onClick={() => setShowHistory(!showHistory)}
          >
            {showHistory ? 'Ocultar historial' : 'Ver historial'}
          </Button>
        </div>
      </div>
      <p className="mt-1 flex flex-wrap items-baseline gap-x-2 text-sm text-ink-soft">
        <span className="text-muted">Patologías:</span>
        <span>{study.pathologies.join(', ')}</span>
        <span aria-hidden="true" className="text-muted">
          ·
        </span>
        <span className="text-muted">Genes a analizar:</span>
        <span>{study.gene_count}</span>
      </p>
      {extra && <div className="mt-3">{extra}</div>}
      {showHistory && (
        <div id={historyId} className="mt-3">
          <StudyHistory studyId={study.id} />
        </div>
      )}
    </Card>
  )
}

/** Display the studies available to the authenticated user. */
export function StudyList({ query, emptyMessage, renderExtra }: Props) {
  const [searchParams] = useSearchParams()

  const requestedStudy = searchParams.get('study_id')
  const requestedStudyId = Number(requestedStudy)

  const hasRequestedStudy = requestedStudy !== null

  if (query.isPending) return <LoadingBlock />

  if (query.isError) {
    return (
      <ErrorState onRetry={() => void query.refetch()} retrying={query.isFetching}>
        {query.error.message}
      </ErrorState>
    )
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
            <StudyItem study={study} extra={renderExtra?.(study)} />
          </li>
        ))}
      </ul>
    </div>
  )
}
