import { ChartFigure } from './ChartFigure'

export interface BarItem {
  label: string
  value: number
  /** The value written, with its unit: "12,5 días". */
  display: string
}

interface Props {
  title: string
  summary: string
  /** Header of the value column of the table alternative. */
  valueHeader: string
  items: BarItem[]
}

const WIDTH = 320
const ROW = 40
const BAR_HEIGHT = 12

/**
 * Horizontal bars, one per row: the name and the value above, the bar below. Built for narrow
 * screens: the drawing is 320 wide and only scales up.
 */
export function BarChart({ title, summary, valueHeader, items }: Props) {
  const max = Math.max(...items.map((item) => item.value), 1)
  return (
    <ChartFigure
      title={title}
      summary={summary}
      columns={['Categoría', valueHeader]}
      rows={items.map((item) => [item.label, item.display])}
    >
      <svg
        viewBox={`0 0 ${WIDTH} ${items.length * ROW}`}
        role="img"
        aria-label={summary}
        className="h-auto w-full max-w-md"
      >
        {items.map((item, index) => {
          const top = index * ROW
          const width = Math.max((item.value / max) * WIDTH, item.value > 0 ? 2 : 0)
          return (
            <g key={item.label}>
              <text x={0} y={top + 13} className="fill-ink text-xs">
                {item.label}
              </text>
              <text x={WIDTH} y={top + 13} textAnchor="end" className="fill-ink-soft text-xs">
                {item.display}
              </text>
              <rect
                x={0}
                y={top + 20}
                width={WIDTH}
                height={BAR_HEIGHT}
                rx={3}
                className="fill-panel-2"
              />
              <rect
                x={0}
                y={top + 20}
                width={width}
                height={BAR_HEIGHT}
                rx={3}
                className="fill-brand"
              />
            </g>
          )
        })}
      </svg>
    </ChartFigure>
  )
}
