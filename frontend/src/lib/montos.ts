// REUTILIZABLE: the only place where amounts are formatted. Argentine format (es-AR):
// "." for thousands and "," for decimals.

/** El monto en su moneda: "$ 1.000,00" en pesos, "US$ 500,00" en dólares. */
export function formatearMonto(monto: number, moneda: string): string {
  return new Intl.NumberFormat('es-AR', { style: 'currency', currency: moneda }).format(monto)
}

const ENTEROS = new Intl.NumberFormat('es-AR', { maximumFractionDigits: 0 })

/** El importe del presupuesto, que está en dólares y es entero: "USD 590". */
export function formatearUsd(monto: number): string {
  return `USD ${ENTEROS.format(monto)}`
}

/** Pesos con centavos: "$ 500.000,00". */
export function formatearArs(monto: number): string {
  return formatearMonto(monto, 'ARS')
}
