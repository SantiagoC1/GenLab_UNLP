import { useId, type ReactNode } from 'react'
import { Table, TD_CLASS, TH_CLASS } from '../Table'

export interface LegendItem {
  label: string
  /** The Tailwind `bg-*` class of the swatch (the same token as the `fill-*` of the series). */
  swatch: string
}

interface Props {
  /** What decision the chart helps to take. It is the title of the figure. */
  title: string
  /** One sentence with what the chart shows, for screen readers (the label of the drawing). */
  summary: string
  /** The same data as a table, for whoever can not read the drawing. */
  columns: string[]
  rows: (string | number)[][]
  legend?: LegendItem[]
  children: ReactNode
}

/**
 * The frame every chart shares: a title that says what to decide, the drawing, a legend that does
 * not rely on color alone and the data in a table under a disclosure.
 */
export function ChartFigure({ title, summary, columns, rows, legend, children }: Props) {
  const headingId = useId()
  return (
    <figure aria-labelledby={headingId} className="rounded-card border border-hair bg-panel p-4">
      <h3 id={headingId} className="text-sm font-semibold text-ink">
        {title}
      </h3>
      <p className="sr-only">{summary}</p>
      {legend && (
        <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-soft">
          {legend.map((item) => (
            <li key={item.label} className="flex items-center gap-1.5">
              <span
                aria-hidden="true"
                className={`inline-block size-3 rounded-sm ${item.swatch}`}
              />
              {item.label}
            </li>
          ))}
        </ul>
      )}
      <div className="mt-3">{children}</div>
      <details className="mt-3 text-sm">
        <summary className="min-h-11 cursor-pointer py-2 text-brand">
          Ver los datos en una tabla
        </summary>
        <Table caption={title}>
          <thead>
            <tr>
              {columns.map((column) => (
                <th key={column} scope="col" className={TH_CLASS}>
                  {column}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, index) => (
              <tr key={index}>
                {row.map((cell, cellIndex) =>
                  cellIndex === 0 ? (
                    <th key={cellIndex} scope="row" className={`${TD_CLASS} font-medium`}>
                      {cell}
                    </th>
                  ) : (
                    <td key={cellIndex} className={TD_CLASS}>
                      {cell}
                    </td>
                  ),
                )}
              </tr>
            ))}
          </tbody>
        </Table>
      </details>
    </figure>
  )
}
