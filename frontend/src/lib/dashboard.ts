import { useQuery } from '@tanstack/react-query'
import { STUDY_STATUS, type StudyState } from '../components/ui/status'
import { api } from './api'

// What the management dashboard API (GET /tablero/...) answers. The backend computes every number;
// the screen only draws what arrives.

export interface StateTime {
  state: StudyState
  mean_seconds: number
  stays: number
}

export interface TimesData {
  by_state: StateTime[]
  monthly_by_state: { month: string; states: StateTime[] }[]
  request_to_result_monthly: { month: string; mean_seconds: number; studies: number }[]
  request_to_result: { mean_seconds: number | null; studies: number }
  notes: string[]
}

export interface BottlenecksData {
  stuck_now: {
    state: StudyState
    total: number
    buckets: { label: string; count: number }[]
    oldest_days: number
  }[]
  without_date: number
  slowest_states: StateTime[]
  notes: string[]
}

export interface InsurerInvoiced {
  insurer: string
  invoiced_usd: number
  studies: number
}

export interface CashData {
  monthly: { month: string; collected_usd: number; discount_usd: number; payments: number }[]
  collected_usd: number
  discount_usd: number
  reference_ars: { amount_ars: number; usd_rate: number; label: string } | null
  invoiced_to_insurers: InsurerInvoiced[]
  notes: string[]
}

export interface PaymentDelaysData {
  threshold_days: number
  overdue: { study_id: number; patient: string; balance_usd: number; days_waiting: number }[]
  overdue_balance_usd: number
  pending_authorizations: {
    study_id: number
    patient: string
    insurer: string
    days_waiting: number | null
  }[]
  notes: string[]
}

export interface DebtsData {
  by_patient: { patient: string; studies: number; balance_usd: number; oldest_days: number }[]
  total_balance_usd: number
  invoiced_to_insurers: InsurerInvoiced[]
  notes: string[]
}

/** The date range of the screen: ISO dates (YYYY-MM-DD), empty when not set. */
export interface DashboardRange {
  since: string
  until: string
}

export const DEFAULT_DELAY_DAYS = 7

/** A reusable read of one indicator. Each one loads, fails and retries on its own. */
export function useDashboard<T>(path: string, params: Record<string, string>, enabled = true) {
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) if (value) query.set(key, value)
  const suffix = query.size > 0 ? `?${query.toString()}` : ''
  return useQuery({
    queryKey: ['tablero', path, params],
    queryFn: () => api<T>(`/tablero/${path}${suffix}`),
    retry: false,
    enabled,
  })
}

export function rangeParams(range: DashboardRange): Record<string, string> {
  return { desde: range.since, hasta: range.until }
}

/** Why a range can not be asked for, or null when it is fine. */
export function rangeError(range: DashboardRange): string | null {
  if (range.since && range.until && range.since > range.until) {
    return 'La fecha desde no puede ser posterior a la fecha hasta.'
  }
  return null
}

// --- formats ---------------------------------------------------------------------------------

const NUMBER = new Intl.NumberFormat('es-AR', { maximumFractionDigits: 1 })
const INTEGER = new Intl.NumberFormat('es-AR', { maximumFractionDigits: 0 })
const SECONDS_PER_DAY = 86400

export function formatInteger(value: number): string {
  return INTEGER.format(value)
}

export function formatUsd(value: number): string {
  return `USD ${INTEGER.format(value)}`
}

export function formatArs(value: number): string {
  return `ARS ${INTEGER.format(value)}`
}

/** Days with one decimal; under a day, hours. */
export function formatDuration(seconds: number): string {
  if (seconds < SECONDS_PER_DAY) return `${NUMBER.format(seconds / 3600)} h`
  return `${NUMBER.format(seconds / SECONDS_PER_DAY)} días`
}

export function toDays(seconds: number): number {
  return Math.round((seconds / SECONDS_PER_DAY) * 10) / 10
}

/** "2026-11" as "nov 26". */
export function formatMonth(month: string): string {
  const [year, number] = month.split('-').map(Number)
  return new Intl.DateTimeFormat('es-AR', {
    month: 'short',
    year: '2-digit',
    timeZone: 'UTC',
  })
    .format(new Date(Date.UTC(year, number - 1, 1)))
    .replace('.', '')
}

export function stateLabel(state: string): string {
  return (STUDY_STATUS as Record<string, { label: string }>)[state]?.label ?? state
}
