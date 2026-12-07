import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, json } from './api'
import { MIS_ESTUDIOS_KEY } from './presupuesto'

// Pago con Mercado Pago (Checkout Pro). Las cuotas las elige y las maneja Mercado Pago: la
// plataforma recibe un único pago aprobado y guarda el plan que eligió el paciente.

/** Lo que se cobraría por Mercado Pago, antes de ir a pagar. */
export interface CondicionesDePago {
  estudio_id: number
  importe_original_usd: number
  importe_usd: number
  /** The same amounts in ARS (USD times the rate of the charge). */
  importe_original_ars?: number
  importe_ars?: number
  cupon: string | null
  /** Lo que cobra Mercado Pago, en su moneda (el presupuesto está en USD). */
  moneda: string
  importe: number
  cuotas_maximas: number
}

export interface Checkout extends CondicionesDePago {
  init_point: string
  preference_id: string
}

/** `sin_pago`: Mercado Pago todavía no tiene ningún pago de ese estudio (solo al consultar). */
export type ResultadoDelPago = 'aprobado' | 'pendiente' | 'rechazado' | 'sin_pago'

export interface ConfirmacionDePago {
  resultado: ResultadoDelPago
  estudio_id: number
  estado_estudio: string
  estado_mp: string | null
  detalle_mp: string | null
  importe_original_usd: number | null
  importe_usd: number | null
  importe_original_ars?: number | null
  /** What was charged, in ARS. */
  importe_ars?: number | null
  /** What the patient actually paid in ARS: with installments, they include the financing. */
  total_pagado_ars?: number | null
  cupon: string | null
  metodo: string | null
  cuotas: number | null
  valor_cuota: number | null
  moneda: string | null
  mp_payment_id: string | null
  pagado_en: string | null
  paciente_avisado: boolean
}

/** Browser navigation. It lives apart so the tests can replace it. */
export const navigation = {
  go: (url: string) => window.location.assign(url),
  /**
   * Opens an empty tab. It must be called synchronously inside the click handler, or the browser
   * takes it for a pop-up and blocks it. Returns null when the browser blocked it. The opener is
   * cut so the checkout page cannot reach back into the platform.
   */
  openBlank: (): Window | null => {
    const tab = window.open('about:blank', '_blank')
    if (tab) tab.opener = null
    return tab
  },
}

export function useCondicionesDePago(estudioId: number | undefined) {
  return useQuery({
    queryKey: ['mercadopago', 'condiciones', estudioId],
    queryFn: () =>
      api<CondicionesDePago>(`/presupuesto_pago/mis-estudios/${estudioId}/pago-mercadopago`),
    enabled: estudioId !== undefined,
    retry: false,
  })
}

/** Creates the charge. The caller decides where to open the Mercado Pago checkout. */
export function useIrAPagarConMercadoPago() {
  return useMutation({
    mutationFn: (estudioId: number) =>
      api<Checkout>(`/presupuesto_pago/mis-estudios/${estudioId}/pago-mercadopago`, {
        method: 'POST',
      }),
  })
}

/**
 * Al volver de Mercado Pago: confirma el pago por su id. Confirmar dos veces el mismo pago
 * devuelve el mismo resultado, así que recargar la pantalla no repite nada.
 */
export function useConfirmarPago(paymentId: string | null) {
  const queryClient = useQueryClient()
  return useQuery({
    queryKey: ['mercadopago', 'confirmacion', paymentId],
    queryFn: async () => {
      const confirmacion = await api<ConfirmacionDePago>(
        '/presupuesto_pago/pago-mercadopago/confirmar',
        { method: 'POST', ...json({ payment_id: paymentId }) },
      )
      // The study may be Pagado now, and the coupon used.
      void queryClient.invalidateQueries({ queryKey: MIS_ESTUDIOS_KEY })
      void queryClient.invalidateQueries({ queryKey: ['cupones', 'asignados'] })
      return confirmacion
    },
    enabled: paymentId !== null,
    retry: false,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
    staleTime: Infinity,
  })
}

/**
 * "Ya pagué": cuando Mercado Pago no devolvió al paciente a la plataforma (en desarrollo local
 * descarta las back_urls), busca el pago del estudio y lo confirma igual que al volver.
 */
export function useConsultarPago() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (estudioId: number) =>
      api<ConfirmacionDePago>(
        `/presupuesto_pago/mis-estudios/${estudioId}/pago-mercadopago/consultar`,
        { method: 'POST' },
      ),
    onSuccess: () => {
      // The study may be Pagado now, and the coupon used.
      void queryClient.invalidateQueries({ queryKey: MIS_ESTUDIOS_KEY })
      void queryClient.invalidateQueries({ queryKey: ['cupones', 'asignados'] })
    },
  })
}

export { formatearMonto } from './montos'

const METODOS: Record<string, string> = {
  mercadopago_credit_card: 'Tarjeta de crédito',
  mercadopago_debit_card: 'Tarjeta de débito',
  mercadopago_account_money: 'Dinero en cuenta de Mercado Pago',
  // The simulated payment of "Pagar el estudio".
  tarjeta_credito: 'Tarjeta de crédito',
  tarjeta_debito: 'Tarjeta de débito',
  transferencia: 'Transferencia',
}

/** El medio con el que se pagó, para el paciente. */
export function describirMetodo(metodo: string | null): string {
  return (metodo && METODOS[metodo]) || 'Mercado Pago'
}

const MOTIVOS_DE_RECHAZO: Record<string, string> = {
  cc_rejected_insufficient_amount: 'La tarjeta no tiene fondos suficientes.',
  cc_rejected_bad_filled_card_number: 'El número de la tarjeta está mal cargado.',
  cc_rejected_bad_filled_date: 'La fecha de vencimiento está mal cargada.',
  cc_rejected_bad_filled_security_code: 'El código de seguridad está mal cargado.',
  cc_rejected_call_for_authorize: 'Tenés que autorizar el pago con tu banco.',
  cc_rejected_card_disabled: 'La tarjeta está inactiva.',
  cc_rejected_blacklist: 'No pudimos procesar la tarjeta.',
  cc_rejected_max_attempts: 'Llegaste al límite de intentos con esa tarjeta.',
}

/** Por qué Mercado Pago no aprobó el pago, si se sabe. */
export function describirRechazo(detalle: string | null): string {
  return (detalle && MOTIVOS_DE_RECHAZO[detalle]) || 'Mercado Pago no aprobó el pago.'
}
