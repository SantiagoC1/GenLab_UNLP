import { act, fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ConfirmDialog } from './ConfirmDialog'
import { EmptyState } from './EmptyState'
import { Skeleton, SkeletonRows, SkeletonText } from './Skeleton'
import { ToastProvider } from './Toast'
import { useToast } from './toast-context'

describe('EmptyState', () => {
  it('dice qué está vacío, por qué y qué hacer', async () => {
    const user = userEvent.setup()
    const onClick = vi.fn()
    render(
      <EmptyState
        title="No hay autorizaciones pendientes"
        description="Aparecen cuando un paciente elige una obra social."
        action={<button onClick={onClick}>Ver estudios</button>}
      />,
    )

    expect(screen.getByText('No hay autorizaciones pendientes')).toBeInTheDocument()
    expect(
      screen.getByText('Aparecen cuando un paciente elige una obra social.'),
    ).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Ver estudios' }))
    expect(onClick).toHaveBeenCalled()
  })

  it('solo con el título también sirve, y el ícono es decoración', () => {
    const { container } = render(<EmptyState title="Sin resultados" icon="search" compact />)

    expect(screen.getByText('Sin resultados')).toBeInTheDocument()
    expect(container.querySelector('svg')).toHaveAttribute('aria-hidden', 'true')
  })
})

describe('Skeleton', () => {
  it('es decoración: lo que se anuncia es "Cargando…", una sola vez por grupo', () => {
    const { container } = render(
      <>
        <SkeletonText lines={3} />
        <SkeletonRows rows={2} label="Cargando estudios…" />
      </>,
    )

    expect(screen.getAllByRole('status')).toHaveLength(2)
    expect(screen.getByText('Cargando…')).toBeInTheDocument()
    expect(screen.getByText('Cargando estudios…')).toBeInTheDocument()
    const bars = container.querySelectorAll('[aria-hidden="true"]')
    expect(bars).toHaveLength(5)
  })

  it('el pulso se apaga con "reducir movimiento" y solo cambia la opacidad', () => {
    const { container } = render(<Skeleton className="h-6 w-40" />)

    expect(container.firstElementChild).toHaveClass(
      'animate-pulse',
      'motion-reduce:animate-none',
      'h-6',
      'w-40',
    )
  })
})

function ToastButtons() {
  const { notify, dismiss } = useToast()
  return (
    <>
      <button onClick={() => notify('Presupuesto emitido.')}>éxito</button>
      <button onClick={() => notify('Una novedad.', 'info')}>info</button>
      <button onClick={() => notify('Falló la conexión.', 'error')}>error</button>
      <button onClick={() => notify('No se cierra solo.', { duration: 0 })}>fijo</button>
      <button onClick={() => dismiss(1)}>cerrar el primero</button>
    </>
  )
}

function renderToasts() {
  return render(
    <ToastProvider>
      <ToastButtons />
    </ToastProvider>,
  )
}

describe('Toast', () => {
  afterEach(() => vi.useRealTimers())

  it('un éxito se anuncia con cortesía y lleva ícono y texto', async () => {
    const user = userEvent.setup()
    renderToasts()

    await user.click(screen.getByRole('button', { name: 'éxito' }))

    const toast = screen.getByRole('status')
    expect(toast).toHaveTextContent('Listo: Presupuesto emitido.')
    expect(toast.querySelector('svg')).toHaveAttribute('aria-hidden', 'true')
    expect(toast.closest('[aria-live]')).toHaveAttribute('aria-live', 'polite')
  })

  it('un error se anuncia de inmediato, como una alerta', async () => {
    const user = userEvent.setup()
    renderToasts()

    await user.click(screen.getByRole('button', { name: 'error' }))

    const toast = screen.getByRole('alert')
    expect(toast).toHaveTextContent('Error: Falló la conexión.')
    expect(toast.closest('[aria-live]')).toHaveAttribute('aria-live', 'assertive')
  })

  it('la información también tiene su texto y su ícono', async () => {
    const user = userEvent.setup()
    renderToasts()

    await user.click(screen.getByRole('button', { name: 'info' }))

    expect(screen.getByRole('status')).toHaveTextContent('Aviso: Una novedad.')
  })

  it('se cierra solo: el éxito a los 5 segundos y el error más tarde', () => {
    vi.useFakeTimers()
    renderToasts()
    act(() => {
      screen.getByRole('button', { name: 'éxito' }).click()
      screen.getByRole('button', { name: 'error' }).click()
    })
    expect(screen.getByText(/Presupuesto emitido/)).toBeInTheDocument()

    act(() => vi.advanceTimersByTime(5000 + 200))
    expect(screen.queryByText(/Presupuesto emitido/)).not.toBeInTheDocument()
    expect(screen.getByText(/Falló la conexión/)).toBeInTheDocument()

    act(() => vi.advanceTimersByTime(4000 + 200))
    expect(screen.queryByText(/Falló la conexión/)).not.toBeInTheDocument()
  })

  it('con duración 0 se queda hasta que se cierra', () => {
    vi.useFakeTimers()
    renderToasts()
    act(() => screen.getByRole('button', { name: 'fijo' }).click())

    act(() => vi.advanceTimersByTime(60_000))

    expect(screen.getByText(/No se cierra solo/)).toBeInTheDocument()
  })

  it('no se cierra mientras se lo señala con el mouse o con el foco', () => {
    vi.useFakeTimers()
    renderToasts()
    act(() => screen.getByRole('button', { name: 'éxito' }).click())
    const toast = screen.getByRole('status')

    fireEvent.mouseEnter(toast)
    act(() => vi.advanceTimersByTime(20_000))
    expect(screen.queryByText(/Presupuesto emitido/)).toBeInTheDocument()

    fireEvent.mouseLeave(toast)
    act(() => vi.advanceTimersByTime(5000 + 200))
    expect(screen.queryByText(/Presupuesto emitido/)).not.toBeInTheDocument()
  })

  it('tiene un botón para cerrarlo, con nombre y un área táctil de 44 px', async () => {
    const user = userEvent.setup()
    renderToasts()
    await user.click(screen.getByRole('button', { name: 'éxito' }))

    const close = screen.getByRole('button', { name: 'Cerrar aviso' })
    expect(close).toHaveClass('min-h-11', 'min-w-11')
    await user.click(close)

    await vi.waitFor(() =>
      expect(screen.queryByText(/Presupuesto emitido/)).not.toBeInTheDocument(),
    )
  })

  it('se puede cerrar desde el código con el id que devolvió notify', async () => {
    const user = userEvent.setup()
    renderToasts()
    await user.click(screen.getByRole('button', { name: 'éxito' }))

    await user.click(screen.getByRole('button', { name: 'cerrar el primero' }))

    await vi.waitFor(() =>
      expect(screen.queryByText(/Presupuesto emitido/)).not.toBeInTheDocument(),
    )
  })

  it('muestra a lo sumo cuatro a la vez', async () => {
    const user = userEvent.setup()
    renderToasts()

    for (let i = 0; i < 6; i++) await user.click(screen.getByRole('button', { name: 'fijo' }))

    expect(screen.getAllByText(/No se cierra solo/)).toHaveLength(4)
  })

  it('usarlo fuera del proveedor da un error claro', () => {
    const spy = vi.spyOn(console, 'error').mockImplementation(() => {})
    expect(() => render(<ToastButtons />)).toThrow(/ToastProvider/)
    spy.mockRestore()
  })
})

describe('ConfirmDialog', () => {
  function Harness({
    variant = 'default',
    loading = false,
    onConfirm = () => {},
  }: {
    variant?: 'default' | 'destructive'
    loading?: boolean
    onConfirm?: () => void
  }) {
    return (
      <ConfirmDialog
        open
        title="¿Pedir el remuestreo del estudio 21?"
        confirmLabel="Pedir el remuestreo"
        variant={variant}
        loading={loading}
        onConfirm={onConfirm}
        onCancel={onCancel}
      >
        El estudio vuelve a Turno sacado.
      </ConfirmDialog>
    )
  }
  const onCancel = vi.fn()
  beforeEach(() => onCancel.mockClear())

  it('es un diálogo con título y descripción, y el botón dice lo que hace', () => {
    render(<Harness />)

    const dialog = screen.getByRole('dialog', { name: '¿Pedir el remuestreo del estudio 21?' })
    expect(dialog).toHaveAccessibleDescription('El estudio vuelve a Turno sacado.')
    expect(screen.getByRole('button', { name: 'Pedir el remuestreo' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Cancelar' })).toBeInTheDocument()
  })

  it('confirmar y cancelar llaman a lo que corresponde', async () => {
    const user = userEvent.setup()
    const onConfirm = vi.fn()
    render(<Harness onConfirm={onConfirm} />)

    await user.click(screen.getByRole('button', { name: 'Pedir el remuestreo' }))
    expect(onConfirm).toHaveBeenCalledTimes(1)
    await user.click(screen.getByRole('button', { name: 'Cancelar' }))
    expect(onCancel).toHaveBeenCalledTimes(1)
  })

  it('Escape cancela', () => {
    render(<Harness />)
    const dialog = screen.getByRole('dialog')

    const event = new Event('cancel', { cancelable: true })
    dialog.dispatchEvent(event)

    expect(onCancel).toHaveBeenCalledTimes(1)
    // the screen decides: the dialog is not closed by the browser on its own
    expect(event.defaultPrevented).toBe(true)
  })

  it('el común empieza con el foco en el botón que confirma', () => {
    render(<Harness />)

    expect(screen.getByRole('button', { name: 'Pedir el remuestreo' })).toHaveFocus()
  })

  it('el destructivo empieza con el foco en "Cancelar" y no se cierra con un clic afuera', async () => {
    const user = userEvent.setup()
    render(<Harness variant="destructive" />)

    expect(screen.getByRole('button', { name: 'Cancelar' })).toHaveFocus()
    await user.click(screen.getByRole('dialog'))
    expect(onCancel).not.toHaveBeenCalled()
  })

  it('el común se cierra con un clic afuera', async () => {
    const user = userEvent.setup()
    render(<Harness />)

    await user.click(screen.getByRole('dialog'))

    expect(onCancel).toHaveBeenCalledTimes(1)
  })

  it('el destructivo usa el botón de peligro', () => {
    render(<Harness variant="destructive" />)

    expect(screen.getByRole('button', { name: 'Pedir el remuestreo' })).toHaveClass(
      'bg-error',
      'text-on-error',
    )
  })

  it('mientras trabaja no se puede cancelar ni con Escape, y el botón muestra que está ocupado', () => {
    render(<Harness loading />)

    expect(screen.getByRole('button', { name: 'Cancelar' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Pedir el remuestreo' })).toHaveAttribute(
      'aria-busy',
      'true',
    )
    screen.getByRole('dialog').dispatchEvent(new Event('cancel', { cancelable: true }))
    expect(onCancel).not.toHaveBeenCalled()
  })

  it('cerrado no se ve', () => {
    render(<ConfirmDialog open={false} title="Oculto" onConfirm={() => {}} onCancel={() => {}} />)

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('se abre y se cierra con la propiedad open', () => {
    const { rerender } = render(
      <ConfirmDialog open={false} title="Título" onConfirm={() => {}} onCancel={() => {}} />,
    )
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()

    rerender(<ConfirmDialog open title="Título" onConfirm={() => {}} onCancel={() => {}} />)
    expect(screen.getByRole('dialog')).toBeInTheDocument()

    rerender(<ConfirmDialog open={false} title="Título" onConfirm={() => {}} onCancel={() => {}} />)
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })
})
