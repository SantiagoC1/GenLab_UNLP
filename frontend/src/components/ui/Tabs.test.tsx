import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { Tabs, type TabItem } from './Tabs'

const ITEMS: TabItem[] = [
  { id: 'detail', label: 'Detalle', content: <p>Contenido del detalle</p> },
  { id: 'history', label: 'Historial', count: 4, content: <p>Contenido del historial</p> },
  { id: 'payments', label: 'Pagos', disabled: true, content: <p>Contenido de pagos</p> },
  { id: 'documents', label: 'Documentos', content: <p>Contenido de documentos</p> },
]

describe('Tabs', () => {
  it('tiene los roles correctos y muestra solo el panel activo', () => {
    render(<Tabs label="Estudio 12" items={ITEMS} />)

    expect(screen.getByRole('tablist', { name: 'Estudio 12' })).toBeInTheDocument()
    expect(screen.getAllByRole('tab')).toHaveLength(4)
    const first = screen.getByRole('tab', { name: 'Detalle' })
    expect(first).toHaveAttribute('aria-selected', 'true')
    const panel = screen.getByRole('tabpanel', { name: 'Detalle' })
    expect(panel).toHaveTextContent('Contenido del detalle')
    expect(first).toHaveAttribute('aria-controls', panel.id)
    expect(screen.queryByText('Contenido del historial')).not.toBeInTheDocument()
  })

  it('solo la pestaña activa está en el orden de tabulación', () => {
    render(<Tabs label="Estudio" items={ITEMS} />)

    expect(screen.getByRole('tab', { name: 'Detalle' })).toHaveAttribute('tabindex', '0')
    expect(screen.getByRole('tab', { name: /Historial/ })).toHaveAttribute('tabindex', '-1')
  })

  it('al hacer clic cambia de panel y de pestaña', async () => {
    const user = userEvent.setup()
    render(<Tabs label="Estudio" items={ITEMS} />)

    await user.click(screen.getByRole('tab', { name: /Historial/ }))

    expect(screen.getByRole('tab', { name: /Historial/ })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByRole('tabpanel')).toHaveTextContent('Contenido del historial')
  })

  it('las flechas mueven entre pestañas, saltan la deshabilitada y dan la vuelta', async () => {
    const user = userEvent.setup()
    render(<Tabs label="Estudio" items={ITEMS} />)
    screen.getByRole('tab', { name: 'Detalle' }).focus()

    await user.keyboard('{ArrowRight}')
    expect(screen.getByRole('tab', { name: /Historial/ })).toHaveFocus()
    await user.keyboard('{ArrowRight}')
    expect(screen.getByRole('tab', { name: 'Documentos' })).toHaveFocus()
    expect(screen.getByRole('tabpanel')).toHaveTextContent('Contenido de documentos')
    await user.keyboard('{ArrowRight}')
    expect(screen.getByRole('tab', { name: 'Detalle' })).toHaveFocus()
    await user.keyboard('{ArrowLeft}')
    expect(screen.getByRole('tab', { name: 'Documentos' })).toHaveFocus()
  })

  it('Inicio y Fin van a la primera y a la última', async () => {
    const user = userEvent.setup()
    render(<Tabs label="Estudio" items={ITEMS} />)
    screen.getByRole('tab', { name: 'Detalle' }).focus()

    await user.keyboard('{End}')
    expect(screen.getByRole('tab', { name: 'Documentos' })).toHaveFocus()
    await user.keyboard('{Home}')
    expect(screen.getByRole('tab', { name: 'Detalle' })).toHaveFocus()
  })

  it('una pestaña deshabilitada no se puede elegir', async () => {
    const user = userEvent.setup()
    render(<Tabs label="Estudio" items={ITEMS} />)

    await user.click(screen.getByRole('tab', { name: 'Pagos' }))

    expect(screen.getByRole('tab', { name: 'Pagos' })).toBeDisabled()
    expect(screen.queryByText('Contenido de pagos')).not.toBeInTheDocument()
  })

  it('muestra la cantidad al lado del nombre', () => {
    render(<Tabs label="Estudio" items={ITEMS} />)

    expect(screen.getByRole('tab', { name: 'Historial 4' })).toBeInTheDocument()
  })

  it('arranca en la pestaña que se le dice', () => {
    render(<Tabs label="Estudio" items={ITEMS} defaultValue="documents" />)

    expect(screen.getByRole('tabpanel')).toHaveTextContent('Contenido de documentos')
  })

  it('se puede manejar desde afuera', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    function Controlled() {
      const [value, setValue] = useState('history')
      return (
        <Tabs
          label="Estudio"
          items={ITEMS}
          value={value}
          onChange={(id) => {
            onChange(id)
            setValue(id)
          }}
        />
      )
    }
    render(<Controlled />)
    expect(screen.getByRole('tabpanel')).toHaveTextContent('Contenido del historial')

    await user.click(screen.getByRole('tab', { name: 'Detalle' }))

    expect(onChange).toHaveBeenCalledWith('detail')
    expect(screen.getByRole('tabpanel')).toHaveTextContent('Contenido del detalle')
  })

  it('con keepMounted los otros paneles siguen en la página, ocultos, con lo escrito', async () => {
    const user = userEvent.setup()
    render(
      <Tabs
        label="Formulario"
        keepMounted
        items={[
          { id: 'a', label: 'Uno', content: <input aria-label="Nota" /> },
          { id: 'b', label: 'Dos', content: <p>Otro</p> },
        ]}
      />,
    )
    await user.type(screen.getByLabelText('Nota'), 'texto')

    await user.click(screen.getByRole('tab', { name: 'Dos' }))
    await user.click(screen.getByRole('tab', { name: 'Uno' }))

    expect(screen.getByLabelText('Nota')).toHaveValue('texto')
    expect(
      screen.getByText('Otro', { selector: 'p' }).closest('[role="tabpanel"]'),
    ).toHaveAttribute('hidden')
  })
})
