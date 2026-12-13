import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { describe, expect, it } from 'vitest'
import { PANTALLAS, initialScreen, type RolId } from './pantallas'
import { mockApi } from '../test-utils'

const ROLES: RolId[] = [
  'administrador_general',
  'gerente_medico',
  'medico_tratante',
  'paciente',
  'administrativo_laboratorio',
  'transportista',
  'bioinformatico',
]

function renderHome(rol: RolId) {
  const Home = PANTALLAS.find((p) => p.rol === rol && p.ruta === 'inicio')!.componente
  return render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <MemoryRouter>
        <Home />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('role home', () => {
  it.each(ROLES)('is the landing screen of %s', (rol) => {
    expect(initialScreen(rol)).toBe('inicio')
  })

  it('shows the next step of each study to the patient', async () => {
    mockApi({
      'GET /presupuesto_pago/mis-estudios': {
        body: [
          { id: 4, estado: 'Creado', cantidad_genes: 3, importe_usd: 100, cobertura: null },
          {
            id: 5,
            estado: 'ResultadoDisponible',
            cantidad_genes: 3,
            importe_usd: 100,
            cobertura: null,
          },
        ],
      },
      'GET /turnos/mis-turnos': { body: [] },
      'GET /avisos/pendientes': { body: { count: 2 } },
      'GET /avisos': { body: [] },
    })
    renderHome('paciente')

    expect(
      await screen.findByRole('link', { name: 'Pagar o elegir cobertura: estudio 4' }),
    ).toHaveAttribute('href', '/paciente/pago')
    expect(screen.getByRole('link', { name: 'Ver el resultado: estudio 5' })).toBeInTheDocument()
    expect(await screen.findByText(/2 avisos sin leer/)).toBeInTheDocument()
    expect(screen.getByText('No tenés un turno programado')).toBeInTheDocument()
  })

  it('lists the budgets to issue for the administrative user, with an empty state for the rest', async () => {
    mockApi({
      'GET /presupuesto_pago/estudios-pendientes': {
        body: [{ id: 9, paciente: 'Paula Ramos', cantidad_genes: 2 }],
      },
      'GET /presupuesto_pago/autorizaciones-pendientes': { body: [] },
      'GET /logistics/batches': { body: [] },
      'GET /turnos/estudios/remuestreables': { body: [] },
      'GET /avisos/pendientes': { body: { count: 0 } },
    })
    renderHome('administrativo_laboratorio')

    expect(await screen.findByText('Estudio 9 · Paula Ramos')).toBeInTheDocument()
    expect(await screen.findByText('No hay autorizaciones pendientes')).toBeInTheDocument()
  })

  it('shows an error with a retry when the data cannot be loaded', async () => {
    mockApi({
      'GET /acceso/users': { status: 500, body: { detail: 'Falló' } },
      'GET /auditoria': { body: [] },
    })
    renderHome('administrador_general')

    expect(await screen.findByRole('button', { name: 'Reintentar' })).toBeInTheDocument()
  })
})
