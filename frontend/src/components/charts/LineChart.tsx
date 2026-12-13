import { ChartFigure } from './ChartFigure'
import { niceMax } from './scale'

export interface Point {
  label: string
  value: number
  /** The value written, with its unit. */
  display: string
}

interface Props {
  title: string
  summary: string
  valueHeader: string
  points: Point[]
}

const HEIGHT = 200
const TOP = 26
const BOTTOM = 28
const SLOT = 56
const MIN_WIDTH = 320

/** One line over time with its value on each point. Wide series scroll sideways. */
export function LineChart({ title, summary, valueHeader, points }: Props) {
  const top = niceMax(Math.max(...points.map((p) => p.value), 0))
  const width = Math.max(MIN_WIDTH, points.length * SLOT + 16)
  const plot = HEIGHT - TOP - BOTTOM
  const x = (index: number) => 8 + SLOT / 2 + index * SLOT
  const y = (value: number) => TOP + plot - (value / top) * plot
  return (
    <ChartFigure
      title={title}
      summary={summary}
      columns={['Mes', valueHeader]}
      rows={points.map((p) => [p.label, p.display])}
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
          {points.length > 1 && (
            <polyline
              points={points.map((p, i) => `${x(i)},${y(p.value)}`).join(' ')}
              fill="none"
              strokeWidth={2}
              strokeLinejoin="round"
              className="stroke-brand"
            />
          )}
          {points.map((point, index) => (
            <g key={point.label}>
              <circle cx={x(index)} cy={y(point.value)} r={4} className="fill-brand" />
              <text
                x={x(index)}
                y={y(point.value) - 9}
                textAnchor="middle"
                className="fill-ink text-[11px]"
              >
                {point.display}
              </text>
              <text
                x={x(index)}
                y={HEIGHT - 8}
                textAnchor="middle"
                className="fill-muted text-[11px]"
              >
                {point.label}
              </text>
            </g>
          ))}
        </svg>
      </div>
    </ChartFigure>
  )
}
