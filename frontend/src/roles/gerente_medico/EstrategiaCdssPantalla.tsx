import { useState } from 'react'
import { Alert } from '../../components/Alert'
import { Button } from '../../components/Button'
import { ErrorState } from '../../components/ErrorState'
import { LoadingRows } from '../../components/Skeleton'
import { ApiError } from '../../lib/api'
import {
  CDSS_STRATEGIES,
  useCdssStrategy,
  useSaveCdssStrategy,
  type CdssStrategy,
} from '../../lib/pathologies'
import { PageHeader } from '../../components/PageHeader'

export default function EstrategiaCdssPantalla() {
  const current = useCdssStrategy()
  const save = useSaveCdssStrategy()
  const [chosen, setChosen] = useState<CdssStrategy | null>(null)

  const selected = chosen ?? current.data?.strategy ?? null
  const changed = selected !== null && selected !== current.data?.strategy

  return (
    <section className="space-y-6">
      <PageHeader title="Estrategia del CDSS" />

      {current.isPending && <LoadingRows rows={3} label="Cargando la estrategia…" />}

      {current.isError && (
        <ErrorState onRetry={() => void current.refetch()} retrying={current.isFetching}>
          {current.error instanceof ApiError
            ? current.error.message
            : 'No pudimos cargar la estrategia. Revisá tu conexión.'}
        </ErrorState>
      )}

      {current.data && (
        <form
          onSubmit={(event) => {
            event.preventDefault()
            if (selected) save.mutate(selected, { onSuccess: () => setChosen(null) })
          }}
          className="space-y-4"
        >
          <fieldset className="space-y-3">
            <legend className="text-sm font-medium text-ink">
              Cómo elige la patología el sistema de soporte a la decisión
            </legend>
            {CDSS_STRATEGIES.map((strategy) => (
              <label
                key={strategy.value}
                className="flex cursor-pointer items-start gap-3 rounded-md border border-line bg-panel p-3"
              >
                <input
                  type="radio"
                  name="cdss-strategy"
                  value={strategy.value}
                  checked={selected === strategy.value}
                  onChange={() => {
                    save.reset()
                    setChosen(strategy.value)
                  }}
                  className="mt-1"
                />
                <span>
                  <span className="block text-sm font-medium text-ink">{strategy.label}</span>
                  <span className="block text-sm text-muted">{strategy.description}</span>
                </span>
              </label>
            ))}
          </fieldset>

          {save.isError && (
            <Alert kind="error">
              {save.error instanceof ApiError
                ? save.error.message
                : 'No pudimos guardar. Revisá tu conexión.'}
            </Alert>
          )}
          {save.isSuccess && <Alert kind="success">Se guardó la estrategia del CDSS.</Alert>}

          <Button type="submit" loading={save.isPending} disabled={!changed}>
            Guardar estrategia
          </Button>
        </form>
      )}
    </section>
  )
}
