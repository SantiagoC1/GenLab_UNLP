import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import {
  THEME_STORAGE_KEY,
  followSystemTheme,
  readPreference,
  resolveTheme,
  setThemePreference,
  syncThemeFromStorage,
  systemTheme,
} from './theme'

/** A `matchMedia` that answers the dark query, and that tells its listeners when it changes. */
function mockSystemTheme(dark: boolean) {
  const listeners = new Set<() => void>()
  const query = {
    get matches() {
      return dark
    },
    addEventListener: (_: string, listener: () => void) => listeners.add(listener),
    removeEventListener: (_: string, listener: () => void) => listeners.delete(listener),
  }
  vi.stubGlobal('matchMedia', () => query)
  window.matchMedia = (() => query) as unknown as typeof window.matchMedia
  return {
    change(next: boolean) {
      dark = next
      listeners.forEach((listener) => listener())
    },
    listeners,
  }
}

const root = document.documentElement

beforeEach(() => {
  localStorage.clear()
  delete root.dataset.theme
  root.style.colorScheme = ''
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('El tema de la interfaz', () => {
  it('sin una elección guardada sigue al sistema', () => {
    mockSystemTheme(true)
    expect(readPreference()).toBe('system')
    expect(resolveTheme('system')).toBe('dark')

    mockSystemTheme(false)
    expect(resolveTheme('system')).toBe('light')
  })

  it('si el navegador no puede decir qué prefiere el sistema, usa el claro', () => {
    window.matchMedia = undefined as unknown as typeof window.matchMedia
    expect(systemTheme()).toBe('light')
    window.matchMedia = (() => {
      throw new Error('no disponible')
    }) as unknown as typeof window.matchMedia
    expect(systemTheme()).toBe('light')
  })

  it.each(['light', 'dark', 'system'] as const)('recupera la elección guardada: %s', (saved) => {
    mockSystemTheme(true)
    localStorage.setItem(THEME_STORAGE_KEY, saved)

    syncThemeFromStorage()

    expect(readPreference()).toBe(saved)
    expect(root.dataset.theme).toBe(saved === 'light' ? 'light' : 'dark')
  })

  it('ignora un valor guardado que no es ninguno de los tres', () => {
    mockSystemTheme(false)
    localStorage.setItem(THEME_STORAGE_KEY, 'azul')

    syncThemeFromStorage()

    expect(readPreference()).toBe('system')
    expect(root.dataset.theme).toBe('light')
  })

  it('al elegir, lo guarda y lo aplica a la página y a los controles nativos', () => {
    mockSystemTheme(false)

    setThemePreference('dark')

    expect(localStorage.getItem(THEME_STORAGE_KEY)).toBe('dark')
    expect(root.dataset.theme).toBe('dark')
    expect(root.style.colorScheme).toBe('dark')

    setThemePreference('light')
    expect(localStorage.getItem(THEME_STORAGE_KEY)).toBe('light')
    expect(root.dataset.theme).toBe('light')
    expect(root.style.colorScheme).toBe('light')
  })

  it('con "sistema" aplica lo que pide el sistema y lo guarda como tal', () => {
    mockSystemTheme(true)

    setThemePreference('system')

    expect(localStorage.getItem(THEME_STORAGE_KEY)).toBe('system')
    expect(root.dataset.theme).toBe('dark')
  })

  it('si el almacenamiento falla, no se rompe: la elección dura hasta cerrar la página', () => {
    mockSystemTheme(false)
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new Error('bloqueado')
    })
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new Error('bloqueado')
    })

    expect(readPreference()).toBe('system')
    expect(() => setThemePreference('dark')).not.toThrow()

    expect(root.dataset.theme).toBe('dark')
  })

  it('con "sistema" acompaña al sistema cuando cambia, y con una elección propia no', () => {
    const system = mockSystemTheme(false)
    setThemePreference('system')
    const stop = followSystemTheme()

    system.change(true)
    expect(root.dataset.theme).toBe('dark')
    system.change(false)
    expect(root.dataset.theme).toBe('light')

    setThemePreference('dark')
    system.change(false)
    expect(root.dataset.theme).toBe('dark')

    stop()
    expect(system.listeners.size).toBe(0)
  })

  it('pone el color del navegador desde el token del fondo', () => {
    mockSystemTheme(false)
    const meta = document.createElement('meta')
    meta.name = 'theme-color'
    meta.content = '#000000'
    document.head.append(meta)
    root.style.setProperty('--color-bg', '#abcdef')

    setThemePreference('light')

    expect(meta.content).toBe('#abcdef')
    meta.remove()
    root.style.removeProperty('--color-bg')
  })
})

describe('El script de index.html, que se ejecuta antes de dibujar la página', () => {
  const html = readFileSync(resolve(process.cwd(), 'index.html'), 'utf8')
  const script = html.match(/<script>([\s\S]*?)<\/script>/)![1]

  it('usa la misma clave que la aplicación', () => {
    expect(script).toContain(`'${THEME_STORAGE_KEY}'`)
  })

  it('declara que la página admite los dos temas, para los controles nativos', () => {
    expect(html).toContain('<meta name="color-scheme" content="light dark" />')
  })

  const casos: Array<[string | null, boolean]> = [
    [null, false],
    [null, true],
    ['light', true],
    ['dark', false],
    ['system', true],
    ['system', false],
    ['azul', true],
  ]
  it.each(casos)(
    'con lo guardado %s y el sistema en oscuro=%s elige lo mismo que la aplicación',
    (saved, dark) => {
      mockSystemTheme(dark)
      if (saved) localStorage.setItem(THEME_STORAGE_KEY, saved)

      new Function(script)()
      const elegidoAntes = root.dataset.theme
      const colorScheme = root.style.colorScheme
      syncThemeFromStorage()

      expect(elegidoAntes).toBe(root.dataset.theme)
      expect(colorScheme).toBe(root.dataset.theme)
    },
  )

  it('si el almacenamiento y la consulta fallan, deja el tema claro y no se rompe', () => {
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new Error('bloqueado')
    })
    window.matchMedia = (() => {
      throw new Error('no disponible')
    }) as unknown as typeof window.matchMedia

    expect(() => new Function(script)()).not.toThrow()

    expect(root.dataset.theme).toBe('light')
  })

  it('no tiene colores: solo pone el atributo que leen los tokens', () => {
    expect(script).not.toMatch(/#[0-9a-fA-F]{3,8}\b|rgb\(/)
  })
})
