import { render, screen, within } from '@testing-library/react'
import { formatDateTime } from './format'
import { Timeline, type TimelineItem } from './Timeline'

const ITEMS: TimelineItem[] = [
  {
    id: 1,
    status: { kind: 'estudio', status: 'Creado' },
    at: '2026-11-10T12:00:00Z',
    actor: 'Dra. Ana Pérez',
  },
  {
    id: 3,
    status: { kind: 'estudio', status: 'TurnoSacado' },
    at: '2026-11-13T12:00:00Z',
    note: 'Laboratorio de extracción Córdoba 1',
  },
  {
    id: 2,
    status: { kind: 'estudio', status: 'Pagado' },
    at: '2026-11-12T15:30:00Z',
    actor: 'Lucía Fernández',
  },
]

const titles = () => screen.getAllByRole('listitem').map((li) => li.querySelector('p')!.textContent)

describe('Timeline', () => {
  it('muestra lo más reciente primero, aunque lleguen desordenados', () => {
    render(<Timeline label="Historial del estudio 12" items={ITEMS} />)

    expect(screen.getByRole('list', { name: 'Historial del estudio 12' })).toBeInTheDocument()
    expect(titles()).toEqual(['Turno sacado', 'Pagado', 'Creado'])
  })

  it('con orden ascendente cuenta la historia desde el principio', () => {
    render(<Timeline label="Historial" items={ITEMS} order="asc" />)

    expect(titles()).toEqual(['Creado', 'Pagado', 'Turno sacado'])
  })

  it('marca el estado actual con texto y con aria-current', () => {
    render(<Timeline label="Historial" items={ITEMS} />)

    const [current, ...others] = screen.getAllByRole('listitem')
    expect(current).toHaveAttribute('aria-current', 'step')
    expect(within(current).getByText('Estado actual')).toBeInTheDocument()
    for (const li of others) expect(li).not.toHaveAttribute('aria-current')
    expect(screen.getAllByText('Estado actual')).toHaveLength(1)
  })

  it('se puede no marcar el actual (para una lista de eventos)', () => {
    render(<Timeline label="Eventos" items={ITEMS} markCurrent={false} />)

    expect(screen.queryByText('Estado actual')).not.toBeInTheDocument()
  })

  it('cada línea dice cuándo, en hora argentina, y quién lo hizo', () => {
    render(<Timeline label="Historial" items={ITEMS} order="asc" />)

    const first = screen.getAllByRole('listitem')[0]
    const time = within(first).getByText(/2026/)
    expect(time.tagName).toBe('TIME')
    expect(time).toHaveAttribute('datetime', '2026-11-10T12:00:00.000Z')
    expect(time.textContent).toBe(formatDateTime('2026-11-10T12:00:00Z'))
    expect(first).toHaveTextContent('Dra. Ana Pérez')
  })

  it('sin quien lo hizo (una señal externa) no inventa un actor', () => {
    render(<Timeline label="Historial" items={[ITEMS[1]]} />)

    expect(screen.getByRole('listitem')).not.toHaveTextContent('·')
  })

  it('muestra la nota', () => {
    render(<Timeline label="Historial" items={ITEMS} />)

    expect(screen.getByText('Laboratorio de extracción Córdoba 1')).toBeInTheDocument()
  })

  it('acepta un título propio y un tono para un evento que no es un estado', () => {
    const { container } = render(
      <Timeline
        label="Respuesta"
        items={[
          {
            id: 1,
            title: 'Demanda presentada',
            tone: 'info',
            at: new Date('2026-11-14T16:45:00Z'),
          },
        ]}
        markCurrent={false}
      />,
    )

    expect(screen.getByText('Demanda presentada')).toBeInTheDocument()
    expect(container.querySelector('li > span')).toHaveClass('bg-info-soft')
  })

  it('los íconos son decoración', () => {
    const { container } = render(<Timeline label="Historial" items={ITEMS} />)

    for (const icon of container.querySelectorAll('svg'))
      expect(icon).toHaveAttribute('aria-hidden', 'true')
  })

  it('una fecha inválida no rompe la línea', () => {
    render(
      <Timeline label="Historial" items={[{ id: 1, title: 'Evento', at: 'no es una fecha' }]} />,
    )

    expect(screen.getByText('Evento')).toBeInTheDocument()
  })
})

describe('formatDateTime', () => {
  it('escribe día, mes, año y hora argentina', () => {
    expect(formatDateTime('2026-11-10T12:00:00Z')).toMatch(/10/)
    expect(formatDateTime('2026-11-10T12:00:00Z')).toMatch(/09:00|9:00/)
  })

  it('con una fecha inválida devuelve vacío', () => {
    expect(formatDateTime('x')).toBe('')
  })
})
