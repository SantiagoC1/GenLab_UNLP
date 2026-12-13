import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { render, screen } from '@testing-library/react'
import { STATE_LABELS } from '../../lib/studies'
import { formatBatchState } from '../../lib/logistics'
import { StatusBadge } from './StatusBadge'
import {
  AUTHORIZATION_STATUS,
  BATCH_STATUS,
  COUPON_STATUS,
  ROUTE_STATUS,
  SHIPMENT_STATUS,
  TURN_STATUS,
  PAYMENT_STATUS,
  STUDY_STATUS,
  TONE_CLASS,
  statusInfo,
  type StatusTone,
} from './status'

describe('El mapa central de estados del estudio', () => {
  it('tiene los 12 estados del ciclo de vida, los mismos que el backend', () => {
    const enums = readFileSync(resolve(process.cwd(), '../backend/app/core/enums.py'), 'utf8')
    const block = enums.slice(
      enums.indexOf('class EstadoEstudio'),
      enums.indexOf('class CdssStrategy'),
    )
    const backend = [...block.matchAll(/=\s*"([A-Za-z]+)"/g)].map((m) => m[1])

    expect(backend).toHaveLength(12)
    expect(Object.keys(STUDY_STATUS).sort()).toEqual([...backend].sort())
  })

  it('usa las mismas palabras que el resto de la aplicación', () => {
    for (const [state, info] of Object.entries(STUDY_STATUS)) {
      expect(info.label, state).toBe(STATE_LABELS[state])
    }
  })

  it('cada estado tiene un ícono, un texto y un tono válido', () => {
    const tones = new Set<StatusTone>(['neutral', 'info', 'success', 'warning', 'danger'])
    for (const family of [
      STUDY_STATUS,
      AUTHORIZATION_STATUS,
      PAYMENT_STATUS,
      TURN_STATUS,
      BATCH_STATUS,
      SHIPMENT_STATUS,
      ROUTE_STATUS,
      COUPON_STATUS,
    ]) {
      for (const info of Object.values(family)) {
        expect(info.label.length).toBeGreaterThan(0)
        expect(info.icon).toBeTruthy()
        expect(tones.has(info.tone)).toBe(true)
      }
    }
  })

  it('un estado desconocido igual muestra su texto, en neutro', () => {
    expect(statusInfo('estudio', 'EstadoNuevo')).toEqual({
      label: 'EstadoNuevo',
      tone: 'neutral',
      icon: 'circle',
    })
  })

  it('lo que sale bien es éxito, lo que falla es peligro y lo que espera es aviso', () => {
    expect(STUDY_STATUS.Pagado.tone).toBe('success')
    expect(STUDY_STATUS.Rechazado.tone).toBe('danger')
    expect(AUTHORIZATION_STATUS.Pendiente.tone).toBe('warning')
    expect(PAYMENT_STATUS.rechazado.tone).toBe('danger')
    expect(PAYMENT_STATUS.sin_pago.tone).toBe('neutral')
  })
})

describe('StatusBadge', () => {
  it.each(Object.keys(STUDY_STATUS))('muestra el ícono y el texto del estado %s', (state) => {
    const { container } = render(<StatusBadge kind="estudio" status={state} />)

    expect(
      screen.getByText(STUDY_STATUS[state as keyof typeof STUDY_STATUS].label),
    ).toBeInTheDocument()
    // the icon is decoration: the text is what a screen reader reads
    const icon = container.querySelector('svg')
    expect(icon).toHaveAttribute('aria-hidden', 'true')
  })

  it('el estado no se dice solo con el color: el texto está siempre', () => {
    render(
      <>
        <StatusBadge kind="autorizacion" status="Rechazado" />
        <StatusBadge kind="pago" status="aprobado" />
        <StatusBadge kind="autorizacion" status="demanda_en_curso" />
      </>,
    )

    expect(screen.getByText('Rechazado')).toBeInTheDocument()
    expect(screen.getByText('Pago aprobado')).toBeInTheDocument()
    expect(screen.getByText('Demanda en curso')).toBeInTheDocument()
  })

  it('el tono sale de los tokens: fondo suave y texto del mismo estado', () => {
    const { container } = render(<StatusBadge kind="estudio" status="Rechazado" />)

    expect(container.firstElementChild).toHaveClass('bg-error-soft', 'text-error')
    expect(TONE_CLASS.success).toBe('bg-ok-soft text-ok')
  })

  it('se puede forzar el texto y el tono', () => {
    const { container } = render(
      <StatusBadge kind="estudio" status="Creado" label="Sin presupuesto" tone="warning" />,
    )

    expect(screen.getByText('Sin presupuesto')).toBeInTheDocument()
    expect(container.firstElementChild).toHaveClass('bg-warn-soft')
  })

  it('los turnos de extracción tienen su propia familia', () => {
    render(
      <>
        <StatusBadge kind="turno" status="Programado" />
        <StatusBadge kind="turno" status="Cancelado" />
        <StatusBadge kind="turno" status="Ausente" />
      </>,
    )

    for (const label of ['Programado', 'Cancelado', 'Ausente']) {
      expect(screen.getByText(label)).toBeInTheDocument()
    }
  })

  it('los lotes, los envíos, los recorridos y los cupones salen del mismo mapa', () => {
    render(
      <>
        <StatusBadge kind="lote" status="RetiroProgramado" />
        <StatusBadge kind="lote" status="EnEvaluacion" />
        <StatusBadge kind="envio" status="Retirado" />
        <StatusBadge kind="recorrido" status="SinRecolectar" />
        <StatusBadge kind="cupon" status="Vigente" />
      </>,
    )

    for (const label of [
      'Retiro programado',
      'En evaluación',
      'Retirado',
      'Sin recolectar',
      'Vigente',
    ]) {
      expect(screen.getByText(label)).toBeInTheDocument()
    }
  })

  it('el texto de los estados de los lotes que usa la lógica sale del mismo mapa', () => {
    for (const state of [
      'Abierto',
      'Cerrado',
      'Autorizado',
      'RetiroProgramado',
      'EnViajeACorea',
    ] as const) {
      expect(formatBatchState(state)).toBe(BATCH_STATUS[state].label)
    }
  })
})
