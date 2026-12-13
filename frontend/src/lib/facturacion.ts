import { useQuery } from '@tanstack/react-query'
import { api } from './api'

/** El comprobante de un estudio del paciente: Emitida (se puede descargar) o Pendiente. */
export interface Comprobante {
  estudio_id: number
  estado: 'Emitida' | 'Pendiente'
  numero: string | null
}

export const COMPROBANTES_KEY = ['facturacion', 'mis-comprobantes'] as const

export function useMisComprobantes() {
  return useQuery({
    queryKey: COMPROBANTES_KEY,
    queryFn: () => api<Comprobante[]>('/facturacion/mis-comprobantes'),
    // Después de pagar el comprobante aparece enseguida: no se confía en una lista vieja.
    refetchOnMount: 'always',
  })
}

export const rutaDelComprobante = (estudioId: number) =>
  `/facturacion/estudios/${estudioId}/comprobante`
