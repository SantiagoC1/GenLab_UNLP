import { ChartFigure } from './ChartFigure'
import { niceMax } from './scale'
import type { Series } from './StackedBarChart'

export interface Column {
  label: string
  values: number[]
}

interface Props {
  title: string
  summary: string
  series: Series[]
  columns: Column[]
  /** How a number of the axis and the total of a column are written. */
  format: (value: number) => string
}

const HEIGHT = 200
const TOP = 22
const BOTTOM = 28
const LEFT = 8
const SLOT = 52
const BAR = 28
const MIN_WIDTH = 320

/**
 * Vertical stacked columns over time. Past 6 columns the drawing keeps its size and the box
 * scrolls sideways, so labels never get squeezed.
 */
export function ColumnChart({ title, summary, series, columns, format }: Props) {
  const totals = columns.map((c) => c.values.reduce((a, b) => a + b, 0))
  const top = niceMax(Math.max(...totals, 0))
  const width = Math.max(MIN_WIDTH, LEFT + columns.length * SLOT + LEFT)
  const plot = HEIGHT - TOP - BOTTOM
  const y = (value: number) => TOP + plot - (value / top) * plot
  return (
    <ChartFigure
      title={title}
      summary={summary}
      legend={series.map((s) => ({ label: s.name, swatch: s.swatch }))}
      columns={['Mes', ...series.map((s) => s.name), 'Total']}
      rows={columns.map((c, index) => [c.label, ...c.values.map(format), format(totals[index])])}
    >
      <div className="overflow-x-auto">
        <svg
          viewBox={`0 0 ${width} ${HEIGHT}`}
          width={width}
          height={HEIGHT}
          role="img"
          aria-label={summary}
          className="max-w-none"
        >
          {[0, top / 2, top].map((tick) => (
            <line
              key={tick}
              x1={0}
              x2={width}
              y1={y(tick)}
              y2={y(tick)}
              className="stroke-hair"
              strokeWidth={1}
            />
          ))}
          {columns.map((column, index) => {
            const x = LEFT + index * SLOT + (SLOT - BAR) / 2
            let base = 0
            return (
              <g key={column.label}>
                {column.values.map((value, seriesIndex) => {
                  const from = base
                  base += value
                  return value > 0 ? (
                    <rect
                      key={series[seriesIndex].name}
                      x={x}
                      y={y(base)}
                      width={BAR}
                      height={y(from) - y(base)}
                      className={series[seriesIndex].fill}
                    />
                  ) : null
                })}
                <text
                  x={x + BAR / 2}
                  y={y(base) - 4}
                  textAnchor="middle"
                  className="fill-ink text-[10px]"
                >
                  {format(totals[index])}
                </text>
                <text
                  x={x + BAR / 2}
                  y={HEIGHT - 8}
                  textAnchor="middle"
                  className="fill-muted text-[11px]"
                >
                  {column.label}
                </text>
              </g>
            )
          })}
        </svg>
      </div>
    </ChartFigure>
  )
}
