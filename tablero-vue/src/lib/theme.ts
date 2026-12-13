import { ref } from 'vue'

export type Theme = 'light' | 'dark'

const THEME_KEY = 'genlab.bi.theme'

/** El tema que eligió la persona; si nunca eligió, el del sistema operativo. */
function initialTheme(): Theme {
  const saved = localStorage.getItem(THEME_KEY)
  if (saved === 'light' || saved === 'dark') return saved
  return matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}

/** El tema actual. Es reactivo: los gráficos y el logo se redibujan cuando cambia. */
export const theme = ref<Theme>(initialTheme())

/**
 * Pone el tema en la página. Primero se cambia el atributo que leen las variables de color y
 * recién después el valor reactivo, para que lo que se redibuje ya encuentre los colores nuevos.
 */
export function applyTheme(value: Theme): void {
  document.documentElement.dataset.theme = value
  theme.value = value
}

/** Cambia entre claro y oscuro y recuerda la elección en este navegador. */
export function toggleTheme(): void {
  const next: Theme = theme.value === 'dark' ? 'light' : 'dark'
  localStorage.setItem(THEME_KEY, next)
  applyTheme(next)
}
