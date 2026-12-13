import { useQuery } from '@tanstack/react-query'
import { api } from './api'
import { getNotifications, getPendingNotifications } from './notifications'

// What the home screens of the roles read. They are the same endpoints (and the same query keys)
// as the screens they link to, so opening one of them does not ask the server again.

export interface BudgetPending {
  id: number
  paciente: string
  cantidad_genes: number
}

export interface AuthorizationPending {
  estudio_id: number
  paciente: string
  obra_social: string
  con_demanda: boolean
}

/** Studies that still have no budget (administrative user). */
export function usePendingBudgets() {
  return useQuery({
    queryKey: ['presupuestos', 'pendientes'],
    queryFn: () => api<BudgetPending[]>('/presupuesto_pago/estudios-pendientes'),
  })
}

/** Studies waiting for the answer of the obra social (administrative user). */
export function usePendingAuthorizations() {
  return useQuery({
    queryKey: ['autorizaciones', 'pendientes'],
    queryFn: () => api<AuthorizationPending[]>('/presupuesto_pago/autorizaciones-pendientes'),
  })
}

/** How many notices the person has not read. */
export function useUnreadCount() {
  return useQuery({
    queryKey: ['avisos', 'pendientes', 'inicio'],
    queryFn: getPendingNotifications,
    retry: false,
  })
}

/** The latest notices, newest first. */
export function useLatestNotices(limit = 5) {
  return useQuery({
    queryKey: ['avisos', 'ultimos', limit],
    queryFn: () => getNotifications(limit, 0),
    retry: false,
  })
}

/** Plural for a count: `plural(2, 'aviso', 'avisos')` → "2 avisos". */
export function plural(count: number, one: string, many: string): string {
  return `${count} ${count === 1 ? one : many}`
}
