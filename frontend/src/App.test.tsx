import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import App from './App'
import { ToastProvider } from './components/ToastProvider'
import { RolProvider } from './roles/RolProvider'
import { ROLES, type Rol } from './roles/roles'
import { startTestSession } from './test-utils'

function renderizar(ruta: string) {
  const queryClient = new QueryClient()
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[ruta]}>
        <ToastProvider>
          <RolProvider>
            <App />
          </RolProvider>
        </ToastProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

/** One screen only that role has, and one only another role has. */
const SOLO_DEL_ROL: Partial<Record<Rol, string>> = {
  paciente: 'Sacar turno de extracción',
  transportista: 'Orden del día',
  gerente_medico: 'Generar cupones de descuento',
  administrativo_laboratorio: 'Registrar la autorización de la obra social',
}

describe('App', () => {
  beforeEach(() => {
    localStorage.clear()
    sessionStorage.clear()
  })

  it('without a session a protected route sends to the login, never to a menu', () => {
    renderizar('/')
    expect(screen.getByRole('heading', { name: 'Ingresar al sistema' })).toBeInTheDocument()
    expect(screen.queryByRole('navigation', { name: 'Principal' })).toBeNull()
  })

  it('a role that was left in the storage by the old dev selector does not give a session', () => {
    localStorage.setItem('genlab.rol-dev', 'gerente_medico')
    renderizar('/gerente_medico/generar-cupones')
    expect(screen.getByRole('heading', { name: 'Ingresar al sistema' })).toBeInTheDocument()
  })

  it.each(Object.entries(SOLO_DEL_ROL))('the %s only sees its own menu', (rol, propio) => {
    startTestSession(rol as Rol)
    renderizar('/')
    const menu = within(screen.getAllByRole('navigation', { name: 'Principal' })[0])
    expect(menu.getByRole('link', { name: propio })).toBeInTheDocument()
    for (const [otro, ajeno] of Object.entries(SOLO_DEL_ROL)) {
      if (otro !== rol) expect(menu.queryByRole('link', { name: ajeno })).toBeNull()
    }
  })

  it.each(ROLES)('there is no role selector for %s, with or without a session', (rol) => {
    startTestSession(rol)
    renderizar('/')
    expect(screen.queryByLabelText('Rol de desarrollo')).toBeNull()
    expect(screen.queryByText('DEV · rol')).toBeNull()
    expect(screen.queryByRole('combobox', { name: /rol/i })).toBeNull()
  })

  it('the role comes from the session and a reload keeps it', () => {
    startTestSession('transportista')
    const primera = renderizar('/')
    expect(screen.getAllByRole('link', { name: 'Orden del día' }).length).toBeGreaterThan(0)
    primera.unmount()
    renderizar('/')
    expect(screen.getAllByRole('link', { name: 'Orden del día' }).length).toBeGreaterThan(0)
    expect(screen.queryByRole('link', { name: 'Sacar turno de extracción' })).toBeNull()
  })

  it('shows "Grupo 5" in the footer, in the login and with a session', () => {
    renderizar('/')
    expect(screen.getByText('Grupo 5')).toBeInTheDocument()
    startTestSession('paciente')
    renderizar('/')
    expect(screen.getAllByText('Grupo 5').length).toBeGreaterThan(0)
  })

  it('shows the role of the session in the mobile header, with the menu closed', () => {
    startTestSession('transportista')
    renderizar('/')
    const header = screen.getAllByRole('banner')[0]
    expect(within(header).getByText('Transportista')).toBeInTheDocument()
  })
})
