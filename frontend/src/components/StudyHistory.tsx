import { formatDuration, useStudyHistory } from '../lib/studies'
import { Alert } from './Alert'
import { LoadingBlock } from './Skeleton'
import { Timeline } from './ui'

/**
 * Los estados por los que pasó el estudio, cada uno con su fecha y quién
 * lo hizo, y cuánto duró el estado anterior. Sin nombre significa
 * que lo cambió una señal externa, como el laboratorio de extracción o
 * FedEx.
 */
export function StudyHistory({ studyId }: { studyId: number }) {
  const history = useStudyHistory(studyId, true)
  if (history.isPending) return <LoadingBlock />
  if (history.isError) return <Alert kind="error">{history.error.message}</Alert>

  return (
    <Timeline
      label={`Historial del estudio ${studyId}`}
      items={history.data.map((change) => ({
        id: change.id,
        status: { kind: 'estudio', status: change.to_state },
        at: change.changed_at,
        actor: change.changed_by_name ?? undefined,
        note:
          change.seconds_since_previous === null
            ? undefined
            : `Duración del estado anterior: ${formatDuration(change.seconds_since_previous)}`,
      }))}
    />
  )
}
