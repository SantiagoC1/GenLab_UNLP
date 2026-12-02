import { useQuery } from '@tanstack/react-query'
import { api } from './api'

// REUTILIZABLE: las pantallas del paciente (cobertura, pago, demanda) leen estos estudios.

export interface Cobertura {
  obra_social: string
  porcentaje: number
  estado: 'Pendiente' | 'Autorizado' | 'Rechazado'
  motivo_rechazo: string | null
  demanda_enviada?: boolean
  demanda_nombre?: string | null
}

export interface CuponAplicado {
  codigo: string
  descuento: number
  importe_original_usd: number
  importe_con_descuento_usd: number
  importe_original_ars?: number
  importe_con_descuento_ars?: number
}

/** How a paid study was paid (only present once it is paid). */
export interface PagoRealizado {
  importe_usd: number
  importe_ars: number
  cupon: string | null
  metodo: string
  cuotas: number | null
  valor_cuota: number | null
  total_pagado_ars: number
  pagado_en: string
}

export interface EstudioDelPaciente {
  id: number
  estado: string
  cantidad_genes: number
  importe_usd: number | null
  importe_ars?: number | null
  cobertura: Cobertura | null
  cupon_aplicado?: CuponAplicado | null
  pago?: PagoRealizado | null
}

export const MIS_ESTUDIOS_KEY = ['presupuesto', 'mis-estudios']

/**
 * Whether the simulated payment is offered. The backend decides it from its configuration
 * (`INTEGRACION_MERCADOPAGO`): with the real Mercado Pago it is not available.
 */
export function useModoDePago() {
  return useQuery({
    queryKey: ['presupuesto', 'modo-de-pago'],
    queryFn: () => api<{ pago_simulado_disponible: boolean }>('/presupuesto_pago/modo-de-pago'),
    retry: false,
  })
}

export function useMisEstudios() {
  return useQuery({
    queryKey: MIS_ESTUDIOS_KEY,
    queryFn: () => api<EstudioDelPaciente[]>('/presupuesto_pago/mis-estudios'),
  })
}
