import { fireEvent, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { mockApi, renderWithQuery } from '../test-utils'
import { ComprobanteButton } from './ComprobanteButton'

const LISTA = 'GET /facturacion/mis-comprobantes'
const PDF = 'GET /facturacion/estudios/4/comprobante'
const EMITIDA = { body: [{ estudio_id: 4, estado: 'Emitida', numero: '0001-00000001' }] }

describe('ComprobanteButton', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('downloads the voucher of the study when it exists', async () => {
    const mock = mockApi({ [LISTA]: EMITIDA, [PDF]: { body: {} } })
    URL.createObjectURL = vi.fn(() => 'blob:comprobante')
    URL.revokeObjectURL = vi.fn()
    renderWithQuery(<ComprobanteButton estudioId={4} />)

    fireEvent.click(await screen.findByRole('button', { name: 'Descargar comprobante' }))

    await waitFor(() =>
      expect(mock.mock.calls.some(([url]) => String(url).endsWith('/estudios/4/comprobante'))).toBe(
        true,
      ),
    )
  })

  it('shows nothing for a study without voucher', async () => {
    const mock = mockApi({ [LISTA]: { body: [{ estudio_id: 9, estado: 'Emitida', numero: 'x' }] } })
    const { container } = renderWithQuery(<ComprobanteButton estudioId={4} />)

    await waitFor(() => expect(mock).toHaveBeenCalled())
    expect(screen.queryByRole('button', { name: 'Descargar comprobante' })).not.toBeInTheDocument()
    expect(container).toBeEmptyDOMElement()
  })

  it('says the voucher is being prepared instead of offering the download', async () => {
    mockApi({ [LISTA]: { body: [{ estudio_id: 4, estado: 'Pendiente', numero: null }] } })
    renderWithQuery(<ComprobanteButton estudioId={4} />)

    expect(await screen.findByText('Comprobante en preparación')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Descargar comprobante' })).not.toBeInTheDocument()
  })

  it('shows an error with retry when the list fails', async () => {
    mockApi({ [LISTA]: { status: 500, body: { detalle: 'Falla' } } })
    renderWithQuery(<ComprobanteButton estudioId={4} />)

    expect(await screen.findByText(/No pudimos consultar tu comprobante/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Reintentar' })).toBeInTheDocument()
  })

  it('shows the error of a failed download', async () => {
    mockApi({
      [LISTA]: EMITIDA,
      [PDF]: {
        status: 409,
        body: {
          detalle: 'El comprobante todavía no se pudo emitir',
          code: 'comprobante_pendiente',
        },
      },
    })
    renderWithQuery(<ComprobanteButton estudioId={4} />)

    fireEvent.click(await screen.findByRole('button', { name: 'Descargar comprobante' }))

    expect(await screen.findByText(/todavía no se pudo emitir/)).toBeInTheDocument()
  })
})
