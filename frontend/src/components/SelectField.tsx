import { useId, type SelectHTMLAttributes } from 'react'
import { FIELD_CLASS } from './TextField'

interface Props extends SelectHTMLAttributes<HTMLSelectElement> {
  label: string
  error?: string
  hint?: string
}

export function SelectField({ label, error, hint, children, ...select }: Props) {
  const id = useId()
  const messageId = `${id}-message`
  return (
    <div>
      <label htmlFor={id} className="block text-sm font-medium text-ink">
        {label}
      </label>
      <select
        id={id}
        aria-invalid={error ? true : undefined}
        aria-describedby={error || hint ? messageId : undefined}
        className={FIELD_CLASS}
        {...select}
      >
        {children}
      </select>
      {(error || hint) && (
        <p id={messageId} className={`mt-1 text-sm ${error ? 'text-error' : 'text-muted'}`}>
          {error ?? hint}
        </p>
      )}
    </div>
  )
}
