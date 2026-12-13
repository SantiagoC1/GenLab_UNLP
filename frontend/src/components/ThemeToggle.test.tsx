import { render, screen, within } from '@testing-library/react'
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

/** Opens the menu and returns the option with that name. */
async function openMenu(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByRole('button', { name: 'Tema' }))
  return screen.getByRole('menu', { name: 'Tema' })
}

async function choose(user: ReturnType<typeof userEvent.setup>, name: string) {
  await openMenu(user)
  await user.click(screen.getByRole('menuitemradio', { name }))
}

describe('El selector de tema', () => {
  it('es un botón chico con el título del tema activo, y por defecto está en sistema', () => {
    render(<ThemeToggle />)

    const boton = screen.getByRole('button', { name: 'Tema' })
    expect(boton).toHaveAttribute('title', 'Tema: Sistema')
    expect(boton).toHaveAttribute('aria-haspopup', 'menu')
    expect(boton).toHaveAttribute('aria-expanded', 'false')
    expect(screen.queryByRole('menu')).not.toBeInTheDocument()
  })

  it('el menú ofrece claro, oscuro y sistema, y marca el activo', async () => {
    const user = userEvent.setup()
    render(<ThemeToggle />)

    const menu = await openMenu(user)

    expect(
      within(menu)
        .getAllByRole('menuitemradio')
        .map((o) => o.textContent),
    ).toEqual(['Claro', 'Oscuro', 'Sistema'])
    expect(screen.getByRole('menuitemradio', { name: 'Sistema' })).toBeChecked()
    expect(screen.getByRole('button', { name: 'Tema' })).toHaveAttribute('aria-expanded', 'true')
  })

  it('al elegir oscuro cambia la página, lo guarda, cierra el menú y marca la opción', async () => {
    const user = userEvent.setup()
    render(<ThemeToggle />)

    await choose(user, 'Oscuro')

    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(document.documentElement.style.colorScheme).toBe('dark')
    expect(localStorage.getItem(THEME_STORAGE_KEY)).toBe('dark')
    expect(screen.queryByRole('menu')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Tema' })).toHaveAttribute('title', 'Tema: Oscuro')

    await openMenu(user)
    expect(screen.getByRole('menuitemradio', { name: 'Oscuro' })).toBeChecked()
    expect(screen.getByRole('menuitemradio', { name: 'Sistema' })).not.toBeChecked()

    await user.click(screen.getByRole('menuitemradio', { name: 'Claro' }))
    expect(document.documentElement.dataset.theme).toBe('light')
    expect(localStorage.getItem(THEME_STORAGE_KEY)).toBe('light')
  })

  it('la elección se mantiene al volver a abrir la aplicación', async () => {
    const user = userEvent.setup()
    const primera = render(<ThemeToggle />)
    await choose(user, 'Oscuro')
    primera.unmount()

    // a new visit: the state of the app is read again from the storage
    delete document.documentElement.dataset.theme
    syncThemeFromStorage()
    render(<ThemeToggle />)

    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(screen.getByRole('button', { name: 'Tema' })).toHaveAttribute('title', 'Tema: Oscuro')
  })

  it('con "sistema" toma el modo del sistema', async () => {
    mockSystemTheme(true)
    const user = userEvent.setup()
    render(<ThemeToggle />)

    await choose(user, 'Claro')
    expect(document.documentElement.dataset.theme).toBe('light')
    await choose(user, 'Sistema')

    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(localStorage.getItem(THEME_STORAGE_KEY)).toBe('system')
  })

  it('se maneja con el teclado: Enter abre, las flechas navegan, Enter elige', async () => {
    const user = userEvent.setup()
    render(<ThemeToggle />)

    screen.getByRole('button', { name: 'Tema' }).focus()
    await user.keyboard('{Enter}')
    // opens with the focus on the chosen option (Sistema)
    expect(screen.getByRole('menuitemradio', { name: 'Sistema' })).toHaveFocus()

    await user.keyboard('{ArrowUp}')
    expect(screen.getByRole('menuitemradio', { name: 'Oscuro' })).toHaveFocus()
    await user.keyboard('{ArrowDown}{ArrowDown}')
    // wraps around to the first one
    expect(screen.getByRole('menuitemradio', { name: 'Claro' })).toHaveFocus()

    await user.keyboard('{ArrowDown}{Enter}')
    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(screen.queryByRole('menu')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Tema' })).toHaveFocus()
  })

  it('Esc cierra el menú y devuelve el foco al botón sin cambiar el tema', async () => {
    const user = userEvent.setup()
    render(<ThemeToggle />)

    await openMenu(user)
    await user.keyboard('{Escape}')

    expect(screen.queryByRole('menu')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Tema' })).toHaveFocus()
    expect(localStorage.getItem(THEME_STORAGE_KEY)).toBeNull()
  })

  it('un clic afuera cierra el menú', async () => {
    const user = userEvent.setup()
    render(
      <>
        <ThemeToggle />
        <p>Afuera</p>
      </>,
    )

    await openMenu(user)
    await user.click(screen.getByText('Afuera'))

    expect(screen.queryByRole('menu')).not.toBeInTheDocument()
  })

  it('no guarda nada si el almacenamiento está bloqueado, pero igual cambia el tema', async () => {
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new Error('bloqueado')
    })
    const user = userEvent.setup()
    render(<ThemeToggle />)

    await choose(user, 'Oscuro')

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

    await choose(user, 'Oscuro')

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

    expect(await screen.findByRole('button', { name: 'Tema' })).toBeInTheDocument()
    expect(screen.getByAltText('GenLab, genética y biotecnología')).toBeInTheDocument()
  })

  it('en el menú de cada rol', async () => {
    startTestSession('paciente')
    mockApi({ 'GET /presupuesto_pago/mis-estudios': { body: [] } })
    renderApp('/paciente/estudios')

    expect(await screen.findByRole('button', { name: 'Tema' })).toBeInTheDocument()
  })
})
