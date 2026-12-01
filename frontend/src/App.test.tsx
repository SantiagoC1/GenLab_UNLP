import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import App from './App'
import { RolProvider } from './roles/RolProvider'

function renderizar(ruta: string) {
  const queryClient = new QueryClient()
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[ruta]}>
        <RolProvider>
          <App />
        </RolProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('App', () => {
  beforeEach(() => {
    localStorage.clear()
    // A local .env.local may set it; these tests start from "unset" unless they say otherwise.
    vi.stubEnv('VITE_DEV_AUTH', undefined)
  })
  afterEach(() => vi.unstubAllEnvs())

  it('muestra el menú del rol paciente por defecto', () => {
    renderizar('/')
    expect(
      screen.getAllByRole('link', { name: 'Sacar turno de extracción' }).length,
    ).toBeGreaterThan(0)
  })

  it('el selector de desarrollo cambia el menú al rol elegido', async () => {
    renderizar('/')
    await userEvent.selectOptions(screen.getAllByLabelText('Rol de desarrollo')[0], 'transportista')
    expect(screen.getAllByRole('link', { name: 'Orden del día' }).length).toBeGreaterThan(0)
    expect(screen.queryByRole('link', { name: 'Sacar turno de extracción' })).toBeNull()
  })
  describe('VITE_DEV_AUTH', () => {
    it('sin definir, una ruta protegida sin sesión muestra el selector de desarrollo', () => {
      renderizar('/')
      expect(screen.getAllByLabelText('Rol de desarrollo').length).toBeGreaterThan(0)
    })

    it('con true se comporta igual que sin definir', () => {
      vi.stubEnv('VITE_DEV_AUTH', 'true')
      renderizar('/')
      expect(screen.getAllByLabelText('Rol de desarrollo').length).toBeGreaterThan(0)
    })

    it('con false, una ruta protegida sin sesión redirige a /ingresar y no hay selector', () => {
      vi.stubEnv('VITE_DEV_AUTH', 'false')
      renderizar('/paciente/turno')
      expect(screen.queryByLabelText('Rol de desarrollo')).toBeNull()
      expect(screen.queryByRole('link', { name: 'Sacar turno de extracción' })).toBeNull()
      expect(screen.getByRole('heading', { name: 'Ingresar al sistema' })).toBeInTheDocument()
    })
  })
})
