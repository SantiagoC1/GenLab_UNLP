import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { BarChart } from './BarChart'
import { ColumnChart } from './ColumnChart'
import { LineChart } from './LineChart'
import { StackedBarChart } from './StackedBarChart'

const SERIES = [
  { name: 'Cobrado', fill: 'fill-brand', swatch: 'bg-brand' },
  { name: 'Descuento', fill: 'fill-cyan', swatch: 'bg-cyan' },
]

describe('BarChart', () => {
  const draw = () =>
    render(
      <BarChart
        title="¿Dónde esperan más?"
        summary="Tiempo medio por estado: Pagado 12 días, Creado 2 días."
        valueHeader="Tiempo medio"
        items={[
          { label: 'Pagado', value: 12, display: '12 días' },
          { label: 'Creado', value: 2, display: '2 días' },
        ]}
      />,
    )

  it('is an image with a text that says what it shows, and a title that says what to decide', () => {
    draw()

    expect(
      screen.getByRole('img', { name: 'Tiempo medio por estado: Pagado 12 días, Creado 2 días.' }),
    ).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: '¿Dónde esperan más?' })).toBeInTheDocument()
  })

  it('draws a bar per item, in proportion, with the value written', () => {
    const { container } = draw()

    const bars = container.querySelectorAll('rect.fill-brand')
    expect(bars).toHaveLength(2)
    expect(Number(bars[0].getAttribute('width'))).toBe(320)
    expect(Number(bars[1].getAttribute('width'))).toBeCloseTo(320 / 6, 1)
    expect(screen.getAllByText('12 días').length).toBeGreaterThan(0)
  })

  it('gives the same data as a table', async () => {
    draw()

    await userEvent.setup().click(screen.getByText('Ver los datos en una tabla'))

    const table = screen.getByRole('table', { name: '¿Dónde esperan más?' })
    expect(within(table).getByRole('columnheader', { name: 'Tiempo medio' })).toBeInTheDocument()
    expect(within(table).getByRole('rowheader', { name: 'Creado' })).toBeInTheDocument()
    expect(within(table).getByRole('cell', { name: '2 días' })).toBeInTheDocument()
  })
})

describe('StackedBarChart', () => {
  it('names every segment in a legend and gives the totals in the table', async () => {
    const { container } = render(
      <StackedBarChart
        title="¿Qué necesita atención?"
        summary="Estudios por estado y antigüedad."
        series={SERIES}
        rows={[
          { label: 'Creado', values: [2, 1] },
          { label: 'Pagado', values: [0, 4] },
        ]}
        formatTotal={(total) => `${total} estudios`}
      />,
    )

    const legend = screen.getAllByRole('list')[0]
    expect(within(legend).getByText('Cobrado')).toBeInTheDocument()
    expect(within(legend).getByText('Descuento')).toBeInTheDocument()
    // a segment with nothing is not drawn
    expect(container.querySelectorAll('rect.fill-brand')).toHaveLength(1)
    expect(container.querySelectorAll('rect.fill-cyan')).toHaveLength(2)

    await userEvent.setup().click(screen.getByText('Ver los datos en una tabla'))
    const row = within(screen.getByRole('table')).getByRole('row', { name: /Pagado/ })
    expect(
      within(row)
        .getAllByRole('cell')
        .map((cell) => cell.textContent),
    ).toEqual(['0', '4', '4'])
  })
})

describe('ColumnChart', () => {
  const columns = [
    { label: 'oct 26', values: [500, 0] },
    { label: 'nov 26', values: [400, 100] },
  ]
  const draw = () =>
    render(
      <ColumnChart
        title="¿Cuánto se cobró?"
        summary="Cobrado por mes."
        series={SERIES}
        columns={columns}
        format={(value) => `${value}`}
      />,
    )

  it('writes the month under each column and the total over it', () => {
    const { container } = draw()

    const drawing = within(screen.getByRole('img'))
    expect(drawing.getByText('oct 26')).toBeInTheDocument()
    expect(drawing.getByText('nov 26')).toBeInTheDocument()
    const totals = [...container.querySelectorAll('text.fill-ink')].map((t) => t.textContent)
    expect(totals).toEqual(['500', '500'])
  })

  it('does not draw a segment with nothing and keeps its size past six months', () => {
    const many = Array.from({ length: 10 }, (_, i) => ({ label: `m${i}`, values: [10, 0] }))
    const { container } = render(
      <ColumnChart
        title="Muchos meses"
        summary="Diez meses."
        series={SERIES}
        columns={many}
        format={(value) => `${value}`}
      />,
    )

    expect(container.querySelectorAll('rect.fill-cyan')).toHaveLength(0)
    expect(container.querySelectorAll('rect.fill-brand')).toHaveLength(10)
    expect(Number(container.querySelector('svg')!.getAttribute('width'))).toBeGreaterThan(320)
  })

  it('is an empty axis, not a crash, when every value is zero', () => {
    render(
      <ColumnChart
        title="Sin nada"
        summary="Todo en cero."
        series={SERIES}
        columns={[{ label: 'oct 26', values: [0, 0] }]}
        format={(value) => `${value}`}
      />,
    )

    expect(screen.getByRole('img', { name: 'Todo en cero.' })).toBeInTheDocument()
  })
})

describe('LineChart', () => {
  it('joins the points with a line and writes each value', () => {
    const { container } = render(
      <LineChart
        title="¿Mejora el tiempo?"
        summary="Tiempo por mes."
        valueHeader="Días"
        points={[
          { label: 'oct 26', value: 40, display: '40 días' },
          { label: 'nov 26', value: 50, display: '50 días' },
        ]}
      />,
    )

    expect(container.querySelectorAll('polyline')).toHaveLength(1)
    expect(container.querySelectorAll('circle')).toHaveLength(2)
    expect(within(screen.getByRole('img')).getByText('50 días')).toBeInTheDocument()
  })

  it('draws a single point without a line', () => {
    const { container } = render(
      <LineChart
        title="Un mes"
        summary="Un solo mes."
        valueHeader="Días"
        points={[{ label: 'nov 26', value: 50, display: '50 días' }]}
      />,
    )

    expect(container.querySelectorAll('polyline')).toHaveLength(0)
    expect(container.querySelectorAll('circle')).toHaveLength(1)
  })
})
