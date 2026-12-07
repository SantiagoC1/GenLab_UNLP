import { render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { PageHeader } from './PageHeader'
import { StatCard, WorkQueueSummary } from './StatCard'

const inRouter = (ui: React.ReactElement) => render(<MemoryRouter>{ui}</MemoryRouter>)

describe('PageHeader', () => {
  it('muestra el título, la descripción y las acciones, la principal al final', () => {
    inRouter(
      <PageHeader
        title="Emitir el presupuesto"
        description="Estudios creados sin presupuesto."
        secondaryActions={<button>Actualizar</button>}
        primaryAction={<button>Emitir</button>}
      />,
    )

    expect(
      screen.getByRole('heading', { level: 1, name: 'Emitir el presupuesto' }),
    ).toBeInTheDocument()
    expect(screen.getByText('Estudios creados sin presupuesto.')).toBeInTheDocument()
    const buttons = screen.getAllByRole('button').map((b) => b.textContent)
    expect(buttons).toEqual(['Actualizar', 'Emitir'])
  })

  it('arma la ruta de navegación: los pasos son enlaces y el último es la página actual', () => {
    inRouter(
      <PageHeader
        title="Detalle"
        breadcrumbs={[
          { label: 'Inicio', to: '/' },
          { label: 'Estudios', to: '/estudios' },
          { label: 'Estudio 12' },
        ]}
      />,
    )

    const nav = screen.getByRole('navigation', { name: 'Ruta de navegación' })
    expect(within(nav).getByRole('link', { name: 'Inicio' })).toHaveAttribute('href', '/')
    expect(within(nav).getByRole('link', { name: 'Estudios' })).toHaveAttribute('href', '/estudios')
    expect(within(nav).queryByRole('link', { name: 'Estudio 12' })).not.toBeInTheDocument()
    expect(within(nav).getByText('Estudio 12')).toHaveAttribute('aria-current', 'page')
  })

  it('sin migas ni acciones solo muestra el título', () => {
    inRouter(<PageHeader title="Solo título" />)

    expect(screen.queryByRole('navigation')).not.toBeInTheDocument()
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })

  it('deja un lugar para lo que da contexto, como los contadores', () => {
    inRouter(
      <PageHeader title="Pendientes">
        <WorkQueueSummary items={[{ id: 'a', label: 'Estudios sin presupuesto', count: 3 }]} />
      </PageHeader>,
    )

    expect(screen.getByRole('region', { name: 'Pendientes' })).toBeInTheDocument()
    expect(screen.getByText('Estudios sin presupuesto')).toBeInTheDocument()
  })
})

describe('StatCard', () => {
  it('muestra el número y qué se cuenta', () => {
    inRouter(<StatCard label="Estudios sin presupuesto" count={3} />)

    expect(screen.getByText('3')).toBeInTheDocument()
    expect(screen.getByText('Estudios sin presupuesto')).toBeInTheDocument()
    expect(screen.getByText('Pendientes')).toBeInTheDocument()
  })

  it('con cero lo dice con texto e ícono, porque cero es una buena noticia', () => {
    const { container } = inRouter(
      <StatCard label="Autorizaciones por registrar" count={0} emptyLabel="Al día" />,
    )

    expect(screen.getByText('0')).toBeInTheDocument()
    expect(screen.getByText('Al día')).toBeInTheDocument()
    expect(container.querySelector('svg')).toHaveAttribute('aria-hidden', 'true')
  })

  it('mientras carga muestra un esqueleto y lo anuncia', () => {
    inRouter(<StatCard label="Remuestreos pendientes" loading />)

    expect(screen.getByRole('status')).toHaveTextContent('Cargando Remuestreos pendientes')
    expect(screen.queryByText('0')).not.toBeInTheDocument()
  })

  it('si no se pudo cargar no inventa un número', () => {
    inRouter(<StatCard label="Turnos de hoy" />)

    expect(screen.getByLabelText('Sin dato')).toBeInTheDocument()
    expect(screen.getByText('No se pudo cargar')).toBeInTheDocument()
  })

  it('con un destino es un enlace entero', () => {
    inRouter(<StatCard label="Estudios sin presupuesto" count={3} to="/presupuestos" />)

    const link = screen.getByRole('link')
    expect(link).toHaveAttribute('href', '/presupuestos')
    expect(link).toHaveTextContent('3')
    expect(link).toHaveTextContent('Estudios sin presupuesto')
  })
})

describe('WorkQueueSummary', () => {
  it('lista los contadores del rol en una sola franja', () => {
    inRouter(
      <WorkQueueSummary
        label="Pendientes del laboratorio"
        items={[
          { id: 'a', label: 'Estudios sin presupuesto', count: 3, to: '/a' },
          { id: 'b', label: 'Autorizaciones por registrar', count: 0 },
          { id: 'c', label: 'Remuestreos pendientes', loading: true },
        ]}
      />,
    )

    const region = screen.getByRole('region', { name: 'Pendientes del laboratorio' })
    expect(within(region).getAllByRole('listitem')).toHaveLength(3)
    expect(within(region).getAllByRole('link')).toHaveLength(1)
    expect(within(region).getByRole('status')).toBeInTheDocument()
  })
})
