interface Props {
  steps: string[]
  /** Zero-based index of the current step. */
  current: number
  /** Names the list of steps for screen readers. */
  label?: string
}

export function Stepper({ steps, current, label = 'Pasos del estudio' }: Props) {
  return (
    <nav aria-label={label} className="mb-6">
      <ol className="flex items-start gap-1 sm:gap-2">
        {steps.map((step, index) => {
          const state = index < current ? 'done' : index === current ? 'current' : 'todo'
          return (
            <li
              key={step}
              aria-current={state === 'current' ? 'step' : undefined}
              className="flex min-w-0 flex-1 flex-col items-center gap-1 text-center"
            >
              <span
                className={`flex size-7 items-center justify-center rounded-full border text-xs font-semibold ${
                  state === 'todo'
                    ? 'border-line bg-panel text-muted'
                    : 'border-brand-solid bg-brand-solid text-on-brand'
                }`}
              >
                {state === 'done' ? '✓' : index + 1}
              </span>
              <span
                className={`text-xs leading-tight ${state === 'current' ? 'font-semibold text-ink' : 'text-muted'}`}
              >
                {step}
              </span>
              <span className="sr-only">
                {state === 'done' ? '(completado)' : state === 'current' ? '(paso actual)' : ''}
              </span>
            </li>
          )
        })}
      </ol>
    </nav>
  )
}
