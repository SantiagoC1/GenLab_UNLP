import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { Icon, type IconName } from './Icon'
import { ToastContext, type ToastApi, type ToastKind } from './toast-context'

interface ToastItem {
  id: number
  message: string
  kind: ToastKind
  duration: number
  leaving: boolean
}

const DEFAULT_MS: Record<ToastKind, number> = { success: 5000, info: 5000, error: 9000 }
const EXIT_MS = 160
const MAX_VISIBLE = 4

const STYLE: Record<ToastKind, { box: string; icon: IconName; label: string }> = {
  success: { box: 'border-success-line bg-ok-soft text-ok', icon: 'check', label: 'Listo' },
  error: { box: 'border-danger-line bg-error-soft text-error', icon: 'warning', label: 'Error' },
  info: { box: 'border-hair bg-panel text-ink', icon: 'info', label: 'Aviso' },
}

/**
 * Short messages about what just happened ("Presupuesto emitido"). Wrap the app (or the page of
 * the kit) once, then call `useToast()`:
 *
 *   const { notify } = useToast()
 *   notify('Presupuesto emitido. El paciente recibió un aviso.')
 *   notify('No se pudo conectar con el módulo de obras sociales.', 'error')
 *
 * Success and info are announced politely; an error is announced right away (`role="alert"`) and
 * stays longer. A message goes away by itself, but not while the pointer or the keyboard focus is
 * on it, and it always has a close button. Only transform and opacity move, and not at all with
 * "reduce motion". It does not replace the screen's own error state: use a toast for the result
 * of an action, not for what the user needs to keep reading.
 */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([])
  const nextId = useRef(1)

  const dismiss = useCallback((id: number) => {
    setToasts((all) => all.map((t) => (t.id === id ? { ...t, leaving: true } : t)))
    window.setTimeout(() => setToasts((all) => all.filter((t) => t.id !== id)), EXIT_MS)
  }, [])

  const notify = useCallback<ToastApi['notify']>((message, options = {}) => {
    const { kind = 'success', duration } = typeof options === 'string' ? { kind: options } : options
    const id = nextId.current++
    setToasts((all) =>
      [...all, { id, message, kind, duration: duration ?? DEFAULT_MS[kind], leaving: false }].slice(
        -MAX_VISIBLE,
      ),
    )
    return id
  }, [])

  const api = useMemo(() => ({ notify, dismiss }), [notify, dismiss])
  const polite = toasts.filter((t) => t.kind !== 'error')
  const assertive = toasts.filter((t) => t.kind === 'error')

  return (
    <ToastContext.Provider value={api}>
      {children}
      {/* The regions exist from the start, so screen readers announce what is added to them. */}
      <div className="pointer-events-none fixed inset-x-0 bottom-0 z-[60] flex flex-col items-center gap-2 px-4 pb-[max(1rem,env(safe-area-inset-bottom))]">
        <div
          aria-live="polite"
          aria-atomic="false"
          className="flex w-full flex-col items-center gap-2"
        >
          {polite.map((t) => (
            <ToastView key={t.id} toast={t} onDismiss={dismiss} />
          ))}
        </div>
        <div
          aria-live="assertive"
          aria-atomic="false"
          className="flex w-full flex-col items-center gap-2"
        >
          {assertive.map((t) => (
            <ToastView key={t.id} toast={t} onDismiss={dismiss} />
          ))}
        </div>
      </div>
    </ToastContext.Provider>
  )
}

function ToastView({ toast, onDismiss }: { toast: ToastItem; onDismiss: (id: number) => void }) {
  const [paused, setPaused] = useState(false)
  const style = STYLE[toast.kind]

  useEffect(() => {
    if (paused || toast.duration === 0 || toast.leaving) return
    const timer = window.setTimeout(() => onDismiss(toast.id), toast.duration)
    return () => window.clearTimeout(timer)
  }, [paused, toast.duration, toast.id, toast.leaving, onDismiss])

  return (
    <div
      role={toast.kind === 'error' ? 'alert' : 'status'}
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      onFocus={() => setPaused(true)}
      onBlur={() => setPaused(false)}
      className={`pointer-events-auto flex w-full max-w-md items-start gap-3 rounded-control border px-3 py-2.5 text-sm shadow-float ${
        toast.leaving ? 'animate-toast-out' : 'animate-toast-in'
      } ${style.box}`}
    >
      <span className="mt-0.5">
        <Icon name={style.icon} size={18} />
        <span className="sr-only">{style.label}: </span>
      </span>
      <p className="min-w-0 flex-1 break-words">{toast.message}</p>
      <button
        type="button"
        aria-label="Cerrar aviso"
        onClick={() => onDismiss(toast.id)}
        className="press -my-1.5 -mr-1.5 flex min-h-11 min-w-11 items-center justify-center rounded-control hover:bg-ink/5"
      >
        <Icon name="x" size={16} />
      </button>
    </div>
  )
}
