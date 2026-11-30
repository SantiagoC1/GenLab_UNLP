import { useCallback, useMemo, useRef, useState, type ReactNode } from 'react'
import { ToastContext, type ToastApi, type ToastKind } from './toast-context'

interface Toast {
  id: number
  message: string
  kind: ToastKind
  leaving: boolean
}

const VISIBLE_MS = 5000
const EXIT_MS = 140

const KIND_CLASS: Record<ToastKind, string> = {
  success: 'border-success-line bg-ok-soft text-ok',
  error: 'border-danger-line bg-error-soft text-error',
  info: 'border-hair bg-panel text-ink',
}
const SYMBOL: Record<ToastKind, string> = { success: '✓', error: '!', info: 'i' }

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([])
  const nextId = useRef(1)

  const dismiss = useCallback((id: number) => {
    setToasts((all) => all.map((t) => (t.id === id ? { ...t, leaving: true } : t)))
    window.setTimeout(() => setToasts((all) => all.filter((t) => t.id !== id)), EXIT_MS)
  }, [])

  const notify = useCallback<ToastApi['notify']>(
    (message, kind = 'success') => {
      const id = nextId.current++
      setToasts((all) => [...all, { id, message, kind, leaving: false }])
      window.setTimeout(() => dismiss(id), VISIBLE_MS)
    },
    [dismiss],
  )

  const api = useMemo(() => ({ notify }), [notify])

  return (
    <ToastContext.Provider value={api}>
      {children}
      {/* The live region exists from the start so screen readers announce what is added to it. */}
      <div
        aria-live="polite"
        aria-atomic="false"
        className="pointer-events-none fixed inset-x-0 bottom-0 z-[60] flex flex-col items-center gap-2 px-4 pb-[max(1rem,env(safe-area-inset-bottom))]"
      >
        {toasts.map((t) => (
          <div
            key={t.id}
            role={t.kind === 'error' ? 'alert' : undefined}
            className={`pointer-events-auto flex w-full max-w-md items-start gap-3 rounded-control border px-3 py-2.5 text-sm shadow-float ${
              t.leaving ? 'animate-toast-out' : 'animate-toast-in'
            } ${KIND_CLASS[t.kind]}`}
          >
            <span
              aria-hidden="true"
              className="mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full border border-current text-xs font-bold"
            >
              {SYMBOL[t.kind]}
            </span>
            <p className="min-w-0 flex-1 break-words">{t.message}</p>
            <button
              type="button"
              aria-label="Cerrar aviso"
              onClick={() => dismiss(t.id)}
              className="press -my-1.5 -mr-1.5 flex min-h-11 min-w-11 items-center justify-center rounded-control text-lg leading-none hover:bg-black/5"
            >
              <span aria-hidden="true">×</span>
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  )
}
