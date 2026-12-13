import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { FilterBar, type FilterGroup } from './FilterBar'

const OPTIONS = [
  { value: 'Pagado', label: 'Pagado', count: 4 },
  { value: 'Creado', label: 'Creado', count: 2 },
  { value: 'Rechazado', label: 'Rechazado' },
]

/** The bar with its state, as a screen would hold it. */
function Harness({
  multiple = true,
  onChange,
  onClear,
}: {
  multiple?: boolean
  onChange?: (group: string, values: string[]) => void
  onClear?: () => void
}) {
  const [search, setSearch] = useState('')
  const [states, setStates] = useState<string[]>([])
  const filters: FilterGroup[] = [
    { id: 'state', label: 'Estado', options: OPTIONS, value: states, multiple },
  ]
  return (
    <>
      <FilterBar
        search={search}
        onSearchChange={setSearch}
        searchLabel="Buscar un estudio"
        filters={filters}
        onFilterChange={(group, values) => {
          setStates(values)
          onChange?.(group, values)
        }}
        onClear={() => {
          setSearch('')
          setStates([])
          onClear?.()
        }}
        resultCount={3}
        resultNoun={['estudio', 'estudios']}
      />
      <button>Otro control</button>
    </>
  )
}

describe('FilterBar', () => {
  it('la búsqueda tiene nombre y es un campo controlado', async () => {
    const user = userEvent.setup()
    render(<Harness />)
    const box = screen.getByRole('searchbox', { name: 'Buscar un estudio' })

    await user.type(box, 'lucía')

    expect(box).toHaveValue('lucía')
  })

  it('los filtros son botones que se prenden y se apagan, y el prendido dice "check" además del color', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<Harness onChange={onChange} />)
    const chip = screen.getByRole('button', { name: /Pagado/ })
    expect(chip).toHaveAttribute('aria-pressed', 'false')
    expect(chip.querySelector('svg')).toBeNull()

    await user.click(chip)

    expect(chip).toHaveAttribute('aria-pressed', 'true')
    expect(chip.querySelector('svg')).not.toBeNull()
    expect(onChange).toHaveBeenLastCalledWith('state', ['Pagado'])
    await user.click(chip)
    expect(chip).toHaveAttribute('aria-pressed', 'false')
    expect(onChange).toHaveBeenLastCalledWith('state', [])
  })

  it('con varias opciones permitidas se suman', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<Harness onChange={onChange} />)

    await user.click(screen.getByRole('button', { name: /Pagado/ }))
    await user.click(screen.getByRole('button', { name: /Creado/ }))

    expect(onChange).toHaveBeenLastCalledWith('state', ['Pagado', 'Creado'])
  })

  it('con una sola opción permitida, elegir otra reemplaza a la anterior', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<Harness multiple={false} onChange={onChange} />)

    await user.click(screen.getByRole('button', { name: /Pagado/ }))
    await user.click(screen.getByRole('button', { name: /Creado/ }))

    expect(onChange).toHaveBeenLastCalledWith('state', ['Creado'])
    expect(screen.getByRole('button', { name: /Pagado/ })).toHaveAttribute('aria-pressed', 'false')
  })

  it('cada grupo de filtros tiene nombre y cada opción muestra cuántos resultados tiene', () => {
    render(<Harness />)

    expect(screen.getByRole('group', { name: 'Estado' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Pagado (4)' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Rechazado' })).toBeInTheDocument()
  })

  it('"Limpiar" solo aparece si hay algo para limpiar, y lo limpia todo', async () => {
    const user = userEvent.setup()
    const onClear = vi.fn()
    render(<Harness onClear={onClear} />)
    expect(screen.queryByRole('button', { name: 'Limpiar' })).not.toBeInTheDocument()

    await user.type(screen.getByRole('searchbox'), 'ana')
    await user.click(screen.getByRole('button', { name: /Pagado/ }))
    await user.click(screen.getByRole('button', { name: 'Limpiar' }))

    expect(onClear).toHaveBeenCalledTimes(1)
    expect(screen.getByRole('searchbox')).toHaveValue('')
    expect(screen.getByRole('button', { name: /Pagado/ })).toHaveAttribute('aria-pressed', 'false')
    expect(screen.queryByRole('button', { name: 'Limpiar' })).not.toBeInTheDocument()
  })

  it('cuenta los resultados y lo anuncia, con singular y plural', () => {
    const { rerender } = render(
      <FilterBar
        search=""
        onSearchChange={() => {}}
        resultCount={1}
        resultNoun={['estudio', 'estudios']}
      />,
    )
    expect(screen.getByText('1 estudio')).toHaveAttribute('aria-live', 'polite')

    rerender(
      <FilterBar
        search=""
        onSearchChange={() => {}}
        resultCount={0}
        resultNoun={['estudio', 'estudios']}
      />,
    )
    expect(screen.getByText('0 estudios')).toBeInTheDocument()
  })

  it('"/" lleva el foco a la búsqueda, salvo que se esté escribiendo en un campo', async () => {
    const user = userEvent.setup()
    render(
      <>
        <Harness />
        <input aria-label="Otro campo" />
      </>,
    )

    await user.click(screen.getByRole('button', { name: 'Otro control' }))
    await user.keyboard('/')
    expect(screen.getByRole('searchbox')).toHaveFocus()
    expect(screen.getByRole('searchbox')).toHaveValue('')

    await user.click(screen.getByLabelText('Otro campo'))
    await user.keyboard('/')
    expect(screen.getByLabelText('Otro campo')).toHaveValue('/')
  })

  it('el atajo se puede apagar', async () => {
    const user = userEvent.setup()
    render(<FilterBar search="" onSearchChange={() => {}} shortcut={false} />)

    await user.keyboard('/')

    expect(screen.getByRole('searchbox')).not.toHaveFocus()
    expect(screen.getByRole('searchbox').getAttribute('placeholder')).not.toContain('(/)')
  })

  it('Escape en la búsqueda la vacía', async () => {
    const user = userEvent.setup()
    render(<Harness />)
    await user.type(screen.getByRole('searchbox'), 'ana')

    await user.keyboard('{Escape}')

    expect(screen.getByRole('searchbox')).toHaveValue('')
  })

  it('está marcada como una región de búsqueda', () => {
    render(<Harness />)

    expect(screen.getByRole('search', { name: 'Buscar y filtrar' })).toBeInTheDocument()
  })
})
