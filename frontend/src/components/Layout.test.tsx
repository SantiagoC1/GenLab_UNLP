import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { readSidebarCollapsed } from '../lib/sidebar'
import { menuGroups } from '../roles/menu'
import { PANTALLAS } from '../roles/pantallas'
import { ROLES } from '../roles/roles'
import { renderApp, startTestSession } from '../test-utils'

const sidebar = () => document.getElementById('main-navigation') as HTMLElement

describe('side menu', () => {
  beforeEach(() => {
    localStorage.clear()
    sessionStorage.clear()
  })

  it.each(ROLES)('groups every visible screen of %s exactly once', (rol) => {
    const visible = PANTALLAS.filter((p) => p.rol === rol && !p.oculta)
    const listed = menuGroups(rol, PANTALLAS).flatMap((g) => g.items)
    expect(listed.map((p) => p.ruta).sort()).toEqual(visible.map((p) => p.ruta).sort())
  })

  it('does not offer the hidden "Ubicación de una muestra" screen in the menu', () => {
    const hidden = PANTALLAS.find(
      (p) => p.rol === 'administrativo_laboratorio' && p.ruta === 'ubicacion-muestra',
    )
    expect(hidden?.oculta).toBe(true)
    const listed = menuGroups('administrativo_laboratorio', PANTALLAS).flatMap((g) => g.items)
    expect(listed.map((p) => p.ruta)).not.toContain('ubicacion-muestra')

    startTestSession('administrativo_laboratorio')
    renderApp('/')
    const menu = within(screen.getAllByRole('navigation', { name: 'Principal' })[0])
    expect(menu.queryByRole('link', { name: /Ubicación de una muestra/ })).not.toBeInTheDocument()
  })

  it('has no group titles for a role with a single group', () => {
    expect(menuGroups('transportista', PANTALLAS)).toHaveLength(1)
    expect(menuGroups('transportista', PANTALLAS)[0].title).toBeNull()
  })

  it('shows the groups of a role with many screens', () => {
    startTestSession('administrativo_laboratorio')
    renderApp('/')
    const menu = within(screen.getAllByRole('navigation', { name: 'Principal' })[0])
    expect(menu.getByRole('group', { name: 'Presupuestos y pagos' })).toBeInTheDocument()
    expect(menu.getByRole('group', { name: 'Muestras y lotes' })).toBeInTheDocument()
  })

  it('marks the active screen with aria-current', () => {
    startTestSession('administrativo_laboratorio')
    renderApp('/administrativo_laboratorio/lotes')
    const menu = within(screen.getAllByRole('navigation', { name: 'Principal' })[0])
    expect(menu.getByRole('link', { name: 'Lotes' })).toHaveAttribute('aria-current', 'page')
  })

  it('keeps the footer fixed: only the list of links scrolls, not the whole panel', () => {
    startTestSession('paciente', { email: 'p@genlab.test' })
    renderApp('/')
    const aside = sidebar()
    const nav = within(aside).getByRole('navigation', { name: 'Principal' })

    expect(aside).toHaveClass('flex-col')
    expect(aside.className).not.toMatch(/(^|\s)overflow-y-auto/)
    expect(nav).toHaveClass('min-h-0', 'flex-1', 'overflow-y-auto')
    // the theme, the user and "Cerrar sesión" live in a block that is not inside the scrolling list
    const logout = within(aside).getByRole('button', { name: 'Cerrar sesión' })
    expect(nav).not.toContainElement(logout)
    expect(logout.parentElement).toHaveClass('shrink-0')
    expect(
      within(logout.parentElement as HTMLElement).getByRole('button', { name: 'Tema' }),
    ).toBeInTheDocument()
  })

  it('shows who is signed in: the e-mail and the role', () => {
    startTestSession('gerente_medico', { email: 'gerente@genlab.test' })
    renderApp('/')
    const aside = within(sidebar())
    expect(aside.getByText('gerente@genlab.test')).toBeInTheDocument()
    expect(aside.getByText('Gerente médico')).toBeInTheDocument()
  })

  it('shows the role alone when the session has no e-mail', () => {
    startTestSession('transportista')
    renderApp('/')
    expect(within(sidebar()).getByText('Transportista')).toBeInTheDocument()
  })

  it('collapses to icons, keeps the names and remembers the choice per user', async () => {
    startTestSession('transportista', { email: 'a@genlab.test' })
    const first = renderApp('/')
    const user = userEvent.setup()
    expect(sidebar()).toHaveAttribute('data-collapsed', 'false')

    await user.click(screen.getByRole('button', { name: 'Contraer menú lateral' }))

    expect(sidebar()).toHaveAttribute('data-collapsed', 'true')
    expect(readSidebarCollapsed('a@genlab.test')).toBe(true)
    // The links keep their accessible names, and each one has a tooltip for sighted users.
    expect(within(sidebar()).getByRole('link', { name: 'Orden del día' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Expandir menú lateral' })).toHaveAttribute(
      'aria-expanded',
      'false',
    )

    first.unmount()
    renderApp('/')
    expect(sidebar()).toHaveAttribute('data-collapsed', 'true')
  })

  it('another user does not inherit the collapsed menu', () => {
    startTestSession('transportista', { email: 'a@genlab.test' })
    localStorage.setItem('genlab.sidebar-collapsed:a@genlab.test', '1')
    startTestSession('transportista', { email: 'b@genlab.test' })
    renderApp('/')
    expect(sidebar()).toHaveAttribute('data-collapsed', 'false')
  })

  it('falls back to expanded when the storage is not available', () => {
    startTestSession('transportista')
    const original = Storage.prototype.getItem
    const getItem = vi.spyOn(Storage.prototype, 'getItem').mockImplementation(function (
      this: Storage,
      key: string,
    ) {
      if (key.startsWith('genlab.sidebar-collapsed')) throw new Error('blocked')
      return original.call(this, key)
    })
    renderApp('/')
    expect(sidebar()).toHaveAttribute('data-collapsed', 'false')
    getItem.mockRestore()
  })

  it('opens as a drawer and closes with Escape, giving the focus back', async () => {
    startTestSession('transportista')
    renderApp('/')
    const user = userEvent.setup()
    const open = screen.getByRole('button', { name: 'Abrir menú' })
    await user.click(open)
    expect(open).toHaveAttribute('aria-expanded', 'true')
    await user.keyboard('{Escape}')
    expect(open).toHaveAttribute('aria-expanded', 'false')
    expect(open).toHaveFocus()
  })
})
