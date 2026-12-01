import { useSyncExternalStore } from 'react'

/**
 * The theme of the interface: what the user chose (light, dark or system) and what that means now.
 *
 * The choice is kept in localStorage. Reading and writing it can fail (private mode, blocked
 * storage), and then the choice only lasts until the page is closed. `index.html` has a small
 * script that applies the saved choice before the first paint, so there is no flash; it uses the
 * same key and the same rule as this file (a test keeps them together).
 */
export type ThemePreference = 'light' | 'dark' | 'system'
export type ResolvedTheme = 'light' | 'dark'

export const THEME_STORAGE_KEY = 'genlab:theme'
export const THEME_PREFERENCES: readonly ThemePreference[] = ['light', 'dark', 'system']
const DARK_QUERY = '(prefers-color-scheme: dark)'

function isPreference(value: unknown): value is ThemePreference {
  return value === 'light' || value === 'dark' || value === 'system'
}

export function readPreference(): ThemePreference {
  try {
    const saved = localStorage.getItem(THEME_STORAGE_KEY)
    return isPreference(saved) ? saved : 'system'
  } catch {
    return 'system'
  }
}

function savePreference(preference: ThemePreference): void {
  try {
    localStorage.setItem(THEME_STORAGE_KEY, preference)
  } catch {
    // Storage is not available: the choice lasts until the page is closed.
  }
}

/** What the operating system or browser asks for. Light when it can not be asked. */
export function systemTheme(): ResolvedTheme {
  try {
    return window.matchMedia(DARK_QUERY).matches ? 'dark' : 'light'
  } catch {
    return 'light'
  }
}

export function resolveTheme(preference: ThemePreference): ResolvedTheme {
  return preference === 'system' ? systemTheme() : preference
}

/** Puts the theme on the page: the attribute the tokens read, and `color-scheme` for the native controls. */
export function applyTheme(resolved: ResolvedTheme): void {
  const root = document.documentElement
  root.dataset.theme = resolved
  root.style.colorScheme = resolved
  // The color of the browser bar comes from the token of the page background.
  const background = getComputedStyle(root).getPropertyValue('--color-bg').trim()
  if (background) {
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', background)
  }
}

interface ThemeState {
  preference: ThemePreference
  resolved: ResolvedTheme
}

let state: ThemeState = { preference: 'system', resolved: 'light' }
const listeners = new Set<() => void>()

function publish(next: ThemeState): void {
  state = next
  applyTheme(next.resolved)
  listeners.forEach((listener) => listener())
}

/** Reads the saved choice and applies it. Called once when the app starts (and by the tests). */
export function syncThemeFromStorage(): void {
  const preference = readPreference()
  publish({ preference, resolved: resolveTheme(preference) })
}

export function setThemePreference(preference: ThemePreference): void {
  savePreference(preference)
  publish({ preference, resolved: resolveTheme(preference) })
}

/** With the system choice, follow the operating system when it changes between light and dark. */
export function followSystemTheme(): () => void {
  let query: MediaQueryList
  try {
    query = window.matchMedia(DARK_QUERY)
  } catch {
    return () => {}
  }
  const onChange = () => {
    if (state.preference === 'system') publish({ preference: 'system', resolved: systemTheme() })
  }
  query.addEventListener?.('change', onChange)
  return () => query.removeEventListener?.('change', onChange)
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

export function useTheme(): ThemeState & { setPreference: (preference: ThemePreference) => void } {
  const current = useSyncExternalStore(
    subscribe,
    () => state,
    () => state,
  )
  return { ...current, setPreference: setThemePreference }
}
