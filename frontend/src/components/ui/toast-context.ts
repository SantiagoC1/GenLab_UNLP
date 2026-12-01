import { createContext, useContext } from 'react'

export type ToastKind = 'success' | 'error' | 'info'

export interface ToastOptions {
  kind?: ToastKind
  /** Milliseconds on screen. Errors stay longer. `0` keeps it until it is closed. */
  duration?: number
}

export interface ToastApi {
  /** Shows a message and returns its id. */
  notify: (message: string, options?: ToastOptions | ToastKind) => number
  dismiss: (id: number) => void
}

export const ToastContext = createContext<ToastApi | null>(null)

export function useToast(): ToastApi {
  const api = useContext(ToastContext)
  if (!api) throw new Error('useToast must be used inside the ToastProvider of components/ui')
  return api
}
