const money = new Intl.NumberFormat('es-AR', {
  style: 'currency',
  currency: 'USD',
  maximumFractionDigits: 0,
})
const decimal = new Intl.NumberFormat('es-AR', { maximumFractionDigits: 1 })
const percent = new Intl.NumberFormat('es-AR', { style: 'percent', maximumFractionDigits: 1 })

/** Importe en dólares, sin centavos. */
export function formatUsd(value: number): string {
  return money.format(value)
}

/** Número con hasta un decimal; "—" cuando no hay dato (promedio sin estudios). */
export function formatNumber(value: number | null): string {
  return value === null ? '—' : decimal.format(value)
}

/** Proporción entre 0 y 1 como porcentaje; "—" cuando no hay dato. */
export function formatRate(value: number | null): string {
  return value === null ? '—' : percent.format(value)
}

/** Fecha ISO (AAAA-MM-DD) como DD/MM/AAAA, sin pasar por la zona horaria del navegador. */
export function formatDate(iso: string): string {
  const [year, month, day] = iso.split('-')
  return `${day}/${month}/${year}`
}

const dateTime = new Intl.DateTimeFormat('es-AR', {
  dateStyle: 'short',
  timeStyle: 'short',
  hourCycle: 'h23',
  timeZone: 'America/Argentina/Buenos_Aires',
})

/** Fecha y hora de un instante, en hora de Buenos Aires como el resto del warehouse. */
export function formatDateTime(iso: string): string {
  return dateTime.format(new Date(iso))
}
