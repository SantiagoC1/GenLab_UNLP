import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { THEME_STORAGE_KEY, syncThemeFromStorage } from '../lib/theme'
import { mockApi, renderApp, startTestSession } from '../test-utils'
import { BrandLogo } from './BrandLogo'
import { ThemeToggle } from './ThemeToggle'

function mockSystemTheme(dark: boolean) {
  const query = {
    matches: dark,
    addEventListener: () => {},
    removeEventListener: () => {},
  }
  window.matchMedia = (() => query) as unknown as typeof window.matchMedia
}

beforeEach(() => {
  localStorage.clear()
  delete document.documentElement.dataset.theme
  mockSystemTheme(false)
  syncThemeFromStorage()
})
afterEach(() => vi.unstubAllGlobals())

describe('El selector de tema', () => {
  it('ofrece claro, oscuro y sistema, y por defecto está en sistema', () => {
    render(<ThemeToggle />)

    const grupo = screen.getByRole('group', { name: 'Tema' })
    expect(grupo).toBeInTheDocument()
    expect(screen.getAllByRole('radio').map((r) => (r as HTMLInputElement).value)).toEqual([
      'light',
      'dark',
      'system',
    ])
    expect(screen.getByRole('radio', { name: 'Sistema' })).toBeChecked()
  })

  it('al elegir oscuro cambia la página, lo guarda y marca la opción', async () => {
    const user = userEvent.setup()
    render(<ThemeToggle />)

    await user.click(screen.getByRole('radio', { name: 'Oscuro' }))

    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(document.documentElement.style.colorScheme).toBe('dark')
    expect(localStorage.getItem(THEME_STORAGE_KEY)).toBe('dark')
    expect(screen.getByRole('radio', { name: 'Oscuro' })).toBeChecked()
    expect(screen.getByRole('radio', { name: 'Sistema' })).not.toBeChecked()

    await user.click(screen.getByRole('radio', { name: 'Claro' }))
    expect(document.documentElement.dataset.theme).toBe('light')
    expect(localStorage.getItem(THEME_STORAGE_KEY)).toBe('light')
  })

  it('la elección se mantiene al volver a abrir la aplicación', async () => {
    const user = userEvent.setup()
    const primera = render(<ThemeToggle />)
    await user.click(screen.getByRole('radio', { name: 'Oscuro' }))
    primera.unmount()

    // a new visit: the state of the app is read again from the storage
    delete document.documentElement.dataset.theme
    syncThemeFromStorage()
    render(<ThemeToggle />)

    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(screen.getByRole('radio', { name: 'Oscuro' })).toBeChecked()
  })

  it('con "sistema" toma el modo del sistema', async () => {
    mockSystemTheme(true)
    const user = userEvent.setup()
    render(<ThemeToggle />)

    await user.click(screen.getByRole('radio', { name: 'Claro' }))
    expect(document.documentElement.dataset.theme).toBe('light')
    await user.click(screen.getByRole('radio', { name: 'Sistema' }))

    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(localStorage.getItem(THEME_STORAGE_KEY)).toBe('system')
  })

  it('se maneja con el teclado: las flechas pasan de una opción a otra', async () => {
    const user = userEvent.setup()
    render(<ThemeToggle />)

    screen.getByRole('radio', { name: 'Sistema' }).focus()
    await user.keyboard('{ArrowLeft}')

    expect(screen.getByRole('radio', { name: 'Oscuro' })).toBeChecked()
    expect(document.documentElement.dataset.theme).toBe('dark')
  })

  it('la versión compacta conserva los nombres para el lector de pantalla', () => {
    render(<ThemeToggle compact />)

    for (const nombre of ['Claro', 'Oscuro', 'Sistema']) {
      expect(screen.getByRole('radio', { name: nombre })).toBeInTheDocument()
    }
  })

  it('no guarda nada si el almacenamiento está bloqueado, pero igual cambia el tema', async () => {
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new Error('bloqueado')
    })
    const user = userEvent.setup()
    render(<ThemeToggle />)

    await user.click(screen.getByRole('radio', { name: 'Oscuro' }))

    expect(document.documentElement.dataset.theme).toBe('dark')
    vi.restoreAllMocks()
  })
})

describe('El logo sigue al tema', () => {
  it('muestra el logo para fondo claro o para fondo oscuro', async () => {
    const user = userEvent.setup()
    render(
      <>
        <ThemeToggle />
        <BrandLogo variant="horizontal" alt="GenLab" />
        <BrandLogo variant="icon" alt="Ícono" />
      </>,
    )
    expect(screen.getByAltText('GenLab')).toHaveAttribute(
      'src',
      '/brand/01_horizontal_light_transparente.svg',
    )

    await user.click(screen.getByRole('radio', { name: 'Oscuro' }))

    expect(screen.getByAltText('GenLab')).toHaveAttribute(
      'src',
      '/brand/01_horizontal_dark_transparente.svg',
    )
    expect(screen.getByAltText('Ícono')).toHaveAttribute(
      'src',
      '/brand/02_icono_dark_transparente.svg',
    )
  })
})

describe('Dónde está el selector', () => {
  it('en la pantalla de ingreso', async () => {
    mockApi({})
    renderApp('/ingresar')

    expect(await screen.findByRole('group', { name: 'Tema' })).toBeInTheDocument()
    expect(screen.getByAltText('GenLab, genética y biotecnología')).toBeInTheDocument()
  })

  it('en el menú de cada rol', async () => {
    startTestSession('paciente')
    mockApi({ 'GET /presupuesto_pago/mis-estudios': { body: [] } })
    renderApp('/paciente/estudios')

    expect(await screen.findByRole('group', { name: 'Tema' })).toBeInTheDocument()
  })
})
