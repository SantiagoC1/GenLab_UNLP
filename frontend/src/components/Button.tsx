import { useId, type ButtonHTMLAttributes } from 'react'

interface Props extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'primary' | 'secondary' | 'danger' | 'ghost'
  loading?: boolean
  /** Visible reason shown under the button while it is disabled (not while it is loading). */
  disabledReason?: string
}

// One primary action per screen. Hover styles only apply on devices that can hover (Tailwind v4 default).
const VARIANTS = {
  primary:
    'border border-transparent bg-brand-solid text-on-brand hover:bg-brand-hover disabled:hover:bg-brand-solid',
  secondary: 'border border-line bg-panel text-ink hover:bg-panel-2 disabled:hover:bg-panel',
  danger:
    'border border-transparent bg-error text-on-error hover:brightness-90 disabled:hover:brightness-100',
  ghost: 'border border-transparent text-brand hover:bg-brand-soft disabled:hover:bg-transparent',
}

export function Button({
  variant = 'primary',
  loading = false,
  disabled,
  disabledReason,
  className = '',
  children,
  ...rest
}: Props) {
  const reasonId = useId()
  const showReason = Boolean(disabledReason && disabled && !loading)
  return (
    <>
      <button
        type="button"
        disabled={Boolean(disabled || loading)}
        aria-busy={loading}
        aria-describedby={showReason ? reasonId : undefined}
        className={`press inline-flex min-h-11 items-center justify-center gap-2 rounded-control px-4 py-2 text-sm font-medium disabled:cursor-not-allowed disabled:opacity-60 ${VARIANTS[variant]} ${className}`}
        {...rest}
      >
        {loading && (
          <span
            aria-hidden="true"
            className="size-4 animate-spin rounded-full border-2 border-current border-t-transparent"
          />
        )}
        {children}
      </button>
      {showReason && (
        <p id={reasonId} className="mt-1 text-sm text-muted">
          {disabledReason}
        </p>
      )}
    </>
  )
}
