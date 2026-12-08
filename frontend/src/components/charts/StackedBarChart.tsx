import { ChartFigure } from './ChartFigure'

export interface Series {
  name: string
  /** The `fill-*` class of the segments and the `bg-*` of the legend swatch, same token. */
  fill: string
  swatch: string
}

export interface StackedRow {
  label: string
  values: number[]
}

interface Props {
  title: string
  summary: string
  series: Series[]
  rows: StackedRow[]
  /** How a total is written at the end of the bar: "3". */
  formatTotal: (total: number) => string
}

const WIDTH = 320
const ROW = 40
const BAR_HEIGHT = 12

/** Horizontal bars split in segments (one per series), with the total at the end of the row. */
export function StackedBarChart({ title, summary, series, rows, formatTotal }: Props) {
  const totals = rows.map((row) => row.values.reduce((a, b) => a + b, 0))
  const max = Math.max(...totals, 1)
  return (
    <ChartFigure
      title={title}
      summary={summary}
      legend={series.map((s) => ({ label: s.name, swatch: s.swatch }))}
      columns={['Categoría', ...series.map((s) => s.name), 'Total']}
      rows={rows.map((row, index) => [row.label, ...row.values, totals[index]])}
    >
      <svg
        viewBox={`0 0 ${WIDTH} ${rows.length * ROW}`}
        role="img"
        aria-label={summary}
        className="h-auto w-full max-w-md"
      >
        {rows.map((row, index) => {
          const top = index * ROW
          let x = 0
          return (
            <g key={row.label}>
              <text x={0} y={top + 13} className="fill-ink text-xs">
                {row.label}
              </text>
              <text x={WIDTH} y={top + 13} textAnchor="end" className="fill-ink-soft text-xs">
                {formatTotal(totals[index])}
              </text>
              <rect
                x={0}
                y={top + 20}
                width={WIDTH}
                height={BAR_HEIGHT}
                rx={3}
                className="fill-panel-2"
              />
              {row.values.map((value, seriesIndex) => {
                const width = (value / max) * WIDTH
                const segment =
                  value > 0 ? (
                    <rect
                      key={series[seriesIndex].name}
                      x={x}
                      y={top + 20}
                      width={width}
                      height={BAR_HEIGHT}
                      className={series[seriesIndex].fill}
                    />
                  ) : null
                x += width
                return segment
              })}
            </g>
          )
        })}
      </svg>
    </ChartFigure>
  )
}
