import { readFileSync, readdirSync } from 'node:fs'
import { resolve } from 'node:path'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import App from '../../App'
import { ToastProvider } from '../ToastProvider'
import { RolProvider } from '../../roles/RolProvider'
import DevUiPage from './DevUiPage'
import { STUDY_STATUS } from './status'

const renderPage = () =>
  render(
    <MemoryRouter>
      <DevUiPage />
    </MemoryRouter>,
  )

describe('La página /dev/ui', () => {
  it('muestra cada componente en todas sus variantes', () => {
    renderPage()

    for (const title of [
      'StatusBadge',
      'StatCard',
      'FilterBar y DataTable',
      'Timeline',
      'EmptyState y Skeleton',
      'Toast',
      'ConfirmDialog',
      'Tabs',
    ]) {
      expect(screen.getByRole('heading', { level: 2, name: title })).toBeInTheDocument()
    }
    // the 12 states of a study are all on the page
    for (const info of Object.values(STUDY_STATUS)) {
      expect(screen.getAllByText(info.label).length).toBeGreaterThan(0)
    }
    expect(screen.getByRole('table', { name: 'Estudios de ejemplo' })).toBeInTheDocument()
    expect(screen.getByRole('table', { name: 'Cargando' })).toHaveAttribute('aria-busy', 'true')
    expect(screen.getByRole('tablist', { name: 'Estudio 12' })).toBeInTheDocument()
  })

  it('tiene el selector de tema para revisar los dos', () => {
    renderPage()

    expect(screen.getByRole('group', { name: 'Tema' })).toBeInTheDocument()
  })

  it('el filtro y la búsqueda de la demostración funcionan', async () => {
    const user = userEvent.setup()
    renderPage()

    await user.type(screen.getByRole('searchbox'), 'Martín')

    expect(screen.getByText('1 estudio')).toBeInTheDocument()
    await user.type(screen.getByRole('searchbox'), ' inexistente')
    expect(screen.getByText('Ningún estudio coincide con la búsqueda')).toBeInTheDocument()
    await user.click(screen.getAllByRole('button', { name: 'Limpiar' })[0])
    expect(screen.getByText('6 estudios')).toBeInTheDocument()
  })

  it('los avisos y la confirmación de la demostración se abren', async () => {
    const user = userEvent.setup()
    renderPage()

    await user.click(screen.getByRole('button', { name: 'Error' }))
    // other alerts are on the page too (the table with an error): the toast is the one with this text
    expect(
      screen.getAllByRole('alert').some((a) => a.textContent?.includes('módulo de obras sociales')),
    ).toBe(true)

    await user.click(screen.getByRole('button', { name: 'Confirmación destructiva' }))
    expect(
      screen.getByRole('dialog', { name: '¿Pedir el remuestreo del estudio 9?' }),
    ).toBeInTheDocument()
  })

    it('the application exposes the UI demonstration route in development', async () => {
    expect(import.meta.env.DEV).toBe(true)

    const queryClient = new QueryClient({
      defaultOptions: {
        queries: {
          retry: false,
        },
      },
    })

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={['/dev/ui']}>
          <RolProvider>
            <ToastProvider>
              <App />
            </ToastProvider>
          </RolProvider>
        </MemoryRouter>
      </QueryClientProvider>,
    )

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Componentes de interfaz' }),
    ).toBeInTheDocument()
  })
})

describe('Los componentes compartidos usan solo tokens', () => {
  const dir = resolve(process.cwd(), 'src/components/ui')
  const files = readdirSync(dir).filter((f) => /\.(tsx?)$/.test(f) && !f.includes('.test.'))

  it.each(files)('%s no tiene colores sueltos', (file) => {
    const source = readFileSync(resolve(dir, file), 'utf8')

    expect(source).not.toMatch(/#[0-9a-fA-F]{3,8}\b/)
    expect(source).not.toMatch(/\b(rgba?|hsla?)\(/)
    expect(source).not.toMatch(
      /\b(text|bg|border|ring|fill|stroke|divide|outline)-(white|black|slate|gray|zinc|neutral|stone|red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose)\b/,
    )
  })

  it.each(files)('%s solo mueve transform y opacidad, y no inventa animaciones', (file) => {
    const source = readFileSync(resolve(dir, file), 'utf8')

    // no inline motion, no transitions on layout properties
    expect(source).not.toMatch(/transition-(all|\[)/)
    expect(source).not.toMatch(/animate-(bounce|spin|ping)/)
  })
})
