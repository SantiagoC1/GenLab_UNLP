import { useId, type InputHTMLAttributes } from 'react'

/** The browser's own "Elegir archivo" button, styled like the secondary buttons of the design system. */
export const FILE_INPUT_CLASS =
  'block min-h-11 w-full cursor-pointer rounded-control border border-line bg-panel text-sm text-ink ' +
  'file:mr-3 file:min-h-11 file:cursor-pointer file:border-0 file:border-r file:border-line ' +
  'file:bg-panel-2 file:px-4 file:py-2 file:text-sm file:font-medium file:text-ink ' +
  'hover:file:bg-hair disabled:cursor-not-allowed disabled:opacity-60'

interface Props extends Omit<InputHTMLAttributes<HTMLInputElement>, 'type' | 'className' | 'id'> {
  label: string
  /** Short help shown under the field (for example, which files are accepted). */
  hint?: string
  error?: string
}

/** A file input with a visible label, a hint and an error tied to the field. */
export function FileField({ label, hint, error, ...rest }: Props) {
  const id = useId()
  const helpId = `${id}-ayuda`
  return (
    <div>
      <label htmlFor={id} className="block text-sm font-medium text-ink">
        {label}
      </label>
      <input
        {...rest}
        id={id}
        type="file"
        aria-invalid={error ? true : undefined}
        aria-describedby={error || hint ? helpId : undefined}
        className={`mt-1 ${FILE_INPUT_CLASS}`}
      />
      {(error || hint) && (
        <p id={helpId} className={`mt-1 text-sm ${error ? 'text-error' : 'text-muted'}`}>
          {error ?? hint}
        </p>
      )}
    </div>
  )
}
