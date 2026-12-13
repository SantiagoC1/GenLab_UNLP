import { BarChart, PieChart } from 'echarts/charts'
import { AriaComponent, GridComponent, LegendComponent, TooltipComponent } from 'echarts/components'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { theme } from './theme'

use([
  BarChart,
  PieChart,
  AriaComponent,
  GridComponent,
  LegendComponent,
  TooltipComponent,
  CanvasRenderer,
])

/**
 * Lee un color de las variables CSS de la página, para que los gráficos usen la misma paleta que
 * el resto del tablero y sigan el modo claro u oscuro del sistema.
 */
export function cssColor(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim()
}

/**
 * Opciones comunes a todos los gráficos: paleta de GenLab, texto y accesibilidad. Lee el tema
 * actual para que el gráfico que la llama se vuelva a calcular cuando se cambia de tema.
 */
export function chartBase() {
  void theme.value
  return {
    color: ['--brand', '--cyan', '--magenta', '--signal', '--ok', '--warn'].map(cssColor),
    aria: { enabled: true },
    textStyle: { color: cssColor('--muted') },
  }
}

/** Línea suave de las grillas, del mismo color que los bordes de los paneles. */
export function gridLine() {
  return { lineStyle: { color: cssColor('--hair') } }
}
