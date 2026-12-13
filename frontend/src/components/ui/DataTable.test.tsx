import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { DataTable, type Column, type SortState } from './DataTable'
import { EmptyState } from './EmptyState'

interface Row {
  id: number
  name: string
  genes: number
  date: string
}

const ROWS: Row[] = [
  { id: 12, name: 'Estudio 12', genes: 6, date: '2026-11-10' },
  { id: 9, name: 'Estudio 9', genes: 8, date: '2026-10-28' },
  { id: 11, name: 'Estudio 11', genes: 5, date: '2026-11-09' },
]

const COLUMNS: Column<Row>[] = [
  { id: 'name', header: 'Estudio', cell: (r) => r.name, sortValue: (r) => r.name, primary: true },
  { id: 'genes', header: 'Genes', cell: (r) => r.genes, sortValue: (r) => r.genes, align: 'end' },
  { id: 'date', header: 'Pedido', cell: (r) => r.date, sortValue: (r) => new Date(r.date) },
  {
    id: 'actions',
    header: 'Acciones',
    cell: (r) => <button>Abrir {r.id}</button>,
    hideInCards: true,
  },
]

function table(props: Partial<React.ComponentProps<typeof DataTable<Row>>> = {}) {
  return (
    <DataTable<Row>
      caption="Estudios"
      columns={COLUMNS}
      rows={ROWS}
      getRowId={(r) => r.id}
      {...props}
    />
  )
}

/** The names of the studies in the order they are shown. */
const shown = () =>
  screen
    .getAllByRole('row')
    .slice(1)
    .map((row) => within(row).queryAllByRole('cell')[0]?.textContent)

function mockWidth(wide: boolean) {
  window.matchMedia = ((query: string) => ({
    matches: wide,
    media: query,
    addEventListener: () => {},
    removeEventListener: () => {},
  })) as unknown as typeof window.matchMedia
}

afterEach(() => {
  delete (window as { matchMedia?: unknown }).matchMedia
})

describe('DataTable: la tabla', () => {
  it('tiene nombre, encabezados y una fila por registro', () => {
    render(table())

    const grid = screen.getByRole('table', { name: 'Estudios' })
    expect(within(grid).getAllByRole('columnheader')).toHaveLength(4)
    expect(within(grid).getAllByRole('row')).toHaveLength(4)
    expect(shown()).toEqual(['Estudio 12', 'Estudio 9', 'Estudio 11'])
  })

  it('el encabezado queda fijo al desplazarse y la altura máxima la define la pantalla', () => {
    const { container } = render(table({ maxHeightClass: 'max-h-96' }))

    expect(container.querySelector('thead')).toHaveClass('sticky', 'top-0')
    expect(container.querySelector('thead')!.parentElement!.parentElement).toHaveClass(
      'max-h-96',
      'overflow-auto',
    )
  })

  it('los números van a la derecha para alinear las cifras', () => {
    render(table())

    expect(screen.getByRole('columnheader', { name: 'Genes' })).toHaveClass('text-right')
    expect(screen.getAllByRole('cell', { name: '6' })[0]).toHaveClass('tabular-nums')
  })
})

describe('DataTable: el orden', () => {
  it('ordena al apretar el encabezado: ascendente, descendente y de vuelta al original', async () => {
    const user = userEvent.setup()
    render(table())
    const header = () => screen.getByRole('columnheader', { name: /Genes/ })
    expect(header()).toHaveAttribute('aria-sort', 'none')

    await user.click(screen.getByRole('button', { name: /Genes/ }))
    expect(header()).toHaveAttribute('aria-sort', 'ascending')
    expect(shown()).toEqual(['Estudio 11', 'Estudio 12', 'Estudio 9'])

    await user.click(screen.getByRole('button', { name: /Genes/ }))
    expect(header()).toHaveAttribute('aria-sort', 'descending')
    expect(shown()).toEqual(['Estudio 9', 'Estudio 12', 'Estudio 11'])

    await user.click(screen.getByRole('button', { name: /Genes/ }))
    expect(header()).toHaveAttribute('aria-sort', 'none')
    expect(shown()).toEqual(['Estudio 12', 'Estudio 9', 'Estudio 11'])
  })

  it('el texto con números se ordena como lo lee una persona: el 9 antes que el 11', async () => {
    const user = userEvent.setup()
    render(table())

    await user.click(screen.getByRole('button', { name: /Estudio/ }))

    expect(shown()).toEqual(['Estudio 9', 'Estudio 11', 'Estudio 12'])
  })

  it('las fechas se ordenan por tiempo', async () => {
    const user = userEvent.setup()
    render(table())

    await user.click(screen.getByRole('button', { name: /Pedido/ }))

    expect(shown()).toEqual(['Estudio 9', 'Estudio 11', 'Estudio 12'])
  })

  it('una columna sin valor de orden no es un botón y no dice aria-sort', () => {
    render(table())

    expect(screen.getByRole('columnheader', { name: 'Acciones' })).not.toHaveAttribute('aria-sort')
    expect(screen.queryByRole('button', { name: 'Acciones' })).not.toBeInTheDocument()
  })

  it('arranca con el orden que se le da', () => {
    render(table({ defaultSort: { id: 'genes', direction: 'desc' } }))

    expect(shown()).toEqual(['Estudio 9', 'Estudio 12', 'Estudio 11'])
  })

  it('lo vacío va al final y los iguales conservan su orden', async () => {
    const user = userEvent.setup()
    const rows: Row[] = [
      { id: 1, name: 'B', genes: 5, date: '2026-01-01' },
      { id: 2, name: 'A', genes: 5, date: '2026-01-01' },
      { id: 3, name: '', genes: 1, date: '2026-01-01' },
    ]
    render(table({ rows }))

    await user.click(screen.getByRole('button', { name: /Genes/ }))
    expect(shown()).toEqual(['', 'B', 'A'])
    await user.click(screen.getByRole('button', { name: /Estudio/ }))
    expect(shown()).toEqual(['A', 'B', ''])
  })

  it('se puede manejar desde afuera', async () => {
    const user = userEvent.setup()
    const onSortChange = vi.fn()
    function Controlled() {
      const [sort, setSort] = useState<SortState>({ id: 'genes', direction: 'asc' })
      return table({
        sort,
        onSortChange: (next) => {
          onSortChange(next)
          setSort(next)
        },
      })
    }
    render(<Controlled />)
    expect(shown()).toEqual(['Estudio 11', 'Estudio 12', 'Estudio 9'])

    await user.click(screen.getByRole('button', { name: /Genes/ }))

    expect(onSortChange).toHaveBeenCalledWith({ id: 'genes', direction: 'desc' })
    expect(shown()).toEqual(['Estudio 9', 'Estudio 12', 'Estudio 11'])
  })
})

describe('DataTable: abrir y marcar filas', () => {
  it('al hacer clic en una fila la abre', async () => {
    const user = userEvent.setup()
    const onRowClick = vi.fn()
    render(table({ onRowClick }))

    await user.click(screen.getByText('Estudio 9'))

    expect(onRowClick).toHaveBeenCalledWith(ROWS[1])
  })

  it('con el teclado se abre con Enter y con Espacio', async () => {
    const user = userEvent.setup()
    const onRowClick = vi.fn()
    render(table({ onRowClick }))
    const row = screen.getAllByRole('row')[1]

    row.focus()
    await user.keyboard('{Enter}')
    await user.keyboard(' ')

    expect(onRowClick).toHaveBeenCalledTimes(2)
    expect(onRowClick).toHaveBeenCalledWith(ROWS[0])
  })

  it('un botón dentro de la fila es del botón: no abre la fila', async () => {
    const user = userEvent.setup()
    const onRowClick = vi.fn()
    render(table({ onRowClick }))

    await user.click(screen.getByRole('button', { name: 'Abrir 9' }))

    expect(onRowClick).not.toHaveBeenCalled()
  })

  it('sin una acción las filas no son enfocables', () => {
    render(table())

    expect(screen.getAllByRole('row')[1]).not.toHaveAttribute('tabindex')
  })

  it('marca la fila abierta, con aria-current, no solo con el color', () => {
    render(table({ onRowClick: () => {}, activeRowId: 9 }))

    const rows = screen.getAllByRole('row').slice(1)
    expect(rows[1]).toHaveAttribute('aria-current', 'true')
    expect(rows[1]).toHaveClass('bg-brand-soft')
    expect(rows[0]).not.toHaveAttribute('aria-current')
  })
})

describe('DataTable: selección', () => {
  it('cada fila tiene su casilla con un nombre que dice cuál es', async () => {
    const user = userEvent.setup()
    const onSelectionChange = vi.fn()
    render(
      table({
        selectable: true,
        onSelectionChange,
        selectionLabel: (r) => `Seleccionar el estudio ${r.id}`,
      }),
    )

    await user.click(screen.getByRole('checkbox', { name: 'Seleccionar el estudio 9' }))

    expect(screen.getByRole('checkbox', { name: 'Seleccionar el estudio 9' })).toBeChecked()
    expect([...onSelectionChange.mock.calls[0][0]]).toEqual([9])
  })

  it('"seleccionar todas" marca y desmarca todo, y queda a medias con una sola', async () => {
    const user = userEvent.setup()
    render(table({ selectable: true }))
    const all = () =>
      screen.getByRole('checkbox', { name: 'Seleccionar todas las filas' }) as HTMLInputElement

    await user.click(screen.getAllByRole('checkbox', { name: 'Seleccionar fila' })[0])
    expect(all().indeterminate).toBe(true)
    expect(all()).not.toBeChecked()

    await user.click(all())
    expect(all()).toBeChecked()
    expect(
      screen
        .getAllByRole('checkbox', { name: 'Seleccionar fila' })
        .every((c) => (c as HTMLInputElement).checked),
    ).toBe(true)

    await user.click(all())
    expect(
      screen
        .getAllByRole('checkbox', { name: 'Seleccionar fila' })
        .some((c) => (c as HTMLInputElement).checked),
    ).toBe(false)
  })

  it('la selección puede venir de afuera', () => {
    render(table({ selectable: true, selectedIds: new Set([11]) }))

    const checks = screen.getAllByRole('checkbox', {
      name: 'Seleccionar fila',
    }) as HTMLInputElement[]
    expect(checks.map((c) => c.checked)).toEqual([false, false, true])
  })

  it('sin filas "seleccionar todas" está deshabilitada', () => {
    render(table({ selectable: true, rows: [] }))

    expect(screen.getByRole('checkbox', { name: 'Seleccionar todas las filas' })).toBeDisabled()
  })
})

describe('DataTable: cargando, vacía y con error', () => {
  it('mientras carga muestra esqueletos y lo anuncia, sin filas', () => {
    const { container } = render(table({ loading: true, loadingRows: 3 }))

    expect(screen.getByRole('table')).toHaveAttribute('aria-busy', 'true')
    expect(screen.getByRole('status')).toHaveTextContent('Cargando…')
    expect(container.querySelectorAll('tbody tr[aria-hidden="true"]')).toHaveLength(3)
    expect(screen.queryByText('Estudio 12')).not.toBeInTheDocument()
  })

  it('vacía dice qué hacer a continuación', () => {
    render(
      table({
        rows: [],
        empty: (
          <EmptyState
            title="No hay estudios sin presupuesto"
            description="Aparecen cuando un médico da de alta un estudio."
          />
        ),
      }),
    )

    expect(screen.getByText('No hay estudios sin presupuesto')).toBeInTheDocument()
    expect(screen.getByText('Aparecen cuando un médico da de alta un estudio.')).toBeInTheDocument()
  })

  it('vacía sin un texto propio igual avisa', () => {
    render(table({ rows: [] }))

    expect(screen.getByText('No hay datos para mostrar')).toBeInTheDocument()
  })

  it('con error muestra el mensaje y deja reintentar', async () => {
    const user = userEvent.setup()
    const onRetry = vi.fn()
    render(table({ error: 'No se pudo cargar la lista de estudios.', onRetry }))

    expect(screen.getByRole('alert')).toHaveTextContent('No se pudo cargar la lista de estudios.')
    expect(screen.queryByText('Estudio 12')).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Reintentar' }))
    expect(onRetry).toHaveBeenCalledTimes(1)
  })

  it('con error y sin reintento no ofrece el botón', () => {
    render(table({ error: 'Falló.' }))

    expect(screen.queryByRole('button', { name: 'Reintentar' })).not.toBeInTheDocument()
  })
})

describe('DataTable: densidad', () => {
  it('cambia entre cómoda y compacta', async () => {
    const user = userEvent.setup()
    render(table({ densityToggle: true }))
    const cell = () => screen.getAllByRole('cell', { name: 'Estudio 12' })[0]
    expect(cell()).toHaveClass('py-3')

    await user.click(screen.getByRole('radio', { name: 'Compacta' }))

    expect(cell()).toHaveClass('py-1.5')
    await user.click(screen.getByRole('radio', { name: 'Cómoda' }))
    expect(cell()).toHaveClass('py-3')
  })

  it('el interruptor solo aparece si se pide', () => {
    render(table())

    expect(screen.queryByRole('radio', { name: 'Compacta' })).not.toBeInTheDocument()
  })

  it('arranca en la densidad que se le da y avisa del cambio', async () => {
    const user = userEvent.setup()
    const onDensityChange = vi.fn()
    render(table({ densityToggle: true, defaultDensity: 'compact', onDensityChange }))

    expect(screen.getByRole('radio', { name: 'Compacta' })).toBeChecked()
    await user.click(screen.getByRole('radio', { name: 'Cómoda' }))
    expect(onDensityChange).toHaveBeenCalledWith('comfortable')
  })
})

describe('DataTable: en pantallas angostas son tarjetas', () => {
  it('con el ancho de un celular pasa a tarjetas con los mismos datos', () => {
    mockWidth(false)
    render(table())

    expect(screen.queryByRole('table')).not.toBeInTheDocument()
    const cards = screen.getAllByRole('listitem')
    expect(cards).toHaveLength(3)
    // the title is the primary column; the rest are name and value; the actions column is left out
    expect(within(cards[0]).getByText('Estudio 12')).toBeInTheDocument()
    expect(within(cards[0]).getByText('Genes')).toBeInTheDocument()
    expect(within(cards[0]).queryByText('Acciones')).not.toBeInTheDocument()
    expect(within(cards[0]).queryByRole('button', { name: 'Abrir 12' })).not.toBeInTheDocument()
  })

  it('con el ancho de una pantalla de escritorio es una tabla', () => {
    mockWidth(true)
    render(table())

    expect(screen.getByRole('table')).toBeInTheDocument()
  })

  it('se puede forzar el diseño', () => {
    mockWidth(true)
    render(table({ layout: 'cards' }))

    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })

  it('en tarjetas también se ordena, se abre con el teclado y se selecciona', async () => {
    const user = userEvent.setup()
    const onRowClick = vi.fn()
    render(
      table({
        layout: 'cards',
        onRowClick,
        selectable: true,
        selectionLabel: (r) => `Elegir ${r.id}`,
      }),
    )

    await user.selectOptions(screen.getByLabelText('Ordenar por'), 'genes')
    expect(
      screen.getAllByRole('listitem').map((c) => within(c).getByText(/Estudio \d+/).textContent),
    ).toEqual(['Estudio 11', 'Estudio 12', 'Estudio 9'])
    await user.click(screen.getByRole('button', { name: /orden ascendente/i }))
    expect(screen.getAllByRole('listitem')[0]).toHaveTextContent('Estudio 9')

    screen.getAllByRole('listitem')[0].focus()
    await user.keyboard('{Enter}')
    expect(onRowClick).toHaveBeenCalledWith(ROWS[1])

    await user.click(screen.getByRole('checkbox', { name: 'Elegir 12' }))
    expect(screen.getByRole('checkbox', { name: 'Elegir 12' })).toBeChecked()
    expect(onRowClick).toHaveBeenCalledTimes(1)
  })

  it('en tarjetas también hay estado de carga, vacío y error', () => {
    const { rerender } = render(table({ layout: 'cards', loading: true }))
    expect(screen.getByRole('status')).toHaveTextContent('Cargando…')

    rerender(table({ layout: 'cards', rows: [] }))
    expect(screen.getByText('No hay datos para mostrar')).toBeInTheDocument()

    rerender(table({ layout: 'cards', error: 'Falló la carga.', onRetry: () => {} }))
    expect(screen.getByRole('alert')).toHaveTextContent('Falló la carga.')
    expect(screen.getByRole('button', { name: 'Reintentar' })).toBeInTheDocument()
  })
})
