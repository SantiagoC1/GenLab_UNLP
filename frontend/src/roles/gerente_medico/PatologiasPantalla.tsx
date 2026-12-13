import { useState } from 'react'
import { Alert } from '../../components/Alert'
import { Button } from '../../components/Button'
import { Card } from '../../components/Card'
import { EmptyState } from '../../components/EmptyState'
import { ErrorState } from '../../components/ErrorState'
import { LoadingRows } from '../../components/Skeleton'
import { PathologyForm } from '../../components/PathologyForm'
import { ApiError } from '../../lib/api'
import { usePathologies, type Pathology } from '../../lib/pathologies'
import { PageHeader } from '../../components/PageHeader'

type Mode = { kind: 'idle' } | { kind: 'creating' } | { kind: 'editing'; id: number }

export default function PatologiasPantalla() {
  const pathologies = usePathologies()
  const [mode, setMode] = useState<Mode>({ kind: 'idle' })
  const [saved, setSaved] = useState('')

  const finish = (pathology: Pathology) => {
    setSaved(`Se guardó la patología ${pathology.name}.`)
    setMode({ kind: 'idle' })
  }

  const open = (next: Mode) => {
    setSaved('')
    setMode(next)
  }

  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <PageHeader title="Patologías lisosomales" />
        {mode.kind !== 'creating' && (
          <Button onClick={() => open({ kind: 'creating' })}>Nueva patología</Button>
        )}
      </div>

      {saved && <Alert kind="success">{saved}</Alert>}

      {mode.kind === 'creating' && (
        <PathologyForm onSaved={finish} onCancel={() => setMode({ kind: 'idle' })} />
      )}

      {pathologies.isPending && <LoadingRows rows={3} label="Cargando patologías…" />}

      {pathologies.isError && (
        <ErrorState onRetry={() => void pathologies.refetch()} retrying={pathologies.isFetching}>
          {pathologies.error instanceof ApiError
            ? pathologies.error.message
            : 'No pudimos cargar las patologías. Revisá tu conexión.'}
        </ErrorState>
      )}

      {pathologies.data?.length === 0 && (
        <EmptyState>
          <p>Todavía no hay patologías cargadas.</p>
          <p className="mt-1">Creá la primera con «Nueva patología».</p>
        </EmptyState>
      )}

      <ul className="space-y-4">
        {pathologies.data?.map((pathology) => (
          <li key={pathology.id}>
            {mode.kind === 'editing' && mode.id === pathology.id ? (
              <PathologyForm
                pathology={pathology}
                onSaved={finish}
                onCancel={() => setMode({ kind: 'idle' })}
              />
            ) : (
              <Card>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-baseline gap-2">
                    <h2 className="text-lg font-semibold text-ink">{pathology.name}</h2>
                    {pathology.code && (
                      <span className="text-sm text-muted">Código: {pathology.code}</span>
                    )}
                  </div>
                  <Button
                    variant="secondary"
                    aria-label={`Editar síntomas de ${pathology.name}`}
                    onClick={() => open({ kind: 'editing', id: pathology.id })}
                  >
                    Editar síntomas
                  </Button>
                </div>
                <p className="mt-2 text-sm text-ink">
                  <span className="font-medium">Síntoma cardinal:</span>{' '}
                  {pathology.cardinal?.term ?? 'Sin definir'}
                </p>
                <p className="mt-1 text-sm text-ink">
                  <span className="font-medium">Síntomas secundarios:</span>{' '}
                  {pathology.secondary.map((symptom) => symptom.term).join(', ') || 'Sin definir'}
                </p>
              </Card>
            )}
          </li>
        ))}
      </ul>
    </section>
  )
}
