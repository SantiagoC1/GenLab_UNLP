import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Alert } from '../../components/Alert'
import { Button } from '../../components/Button'
import { EmptyState } from '../../components/EmptyState'
import { ErrorState } from '../../components/ErrorState'
import { PageContainer } from '../../components/PageContainer'
import { PageHeader } from '../../components/PageHeader'
import { SelectField } from '../../components/SelectField'
import { LoadingBlock } from '../../components/Skeleton'
import { useToast } from '../../components/toast-context'
import { errorMessage } from '../../lib/api'
import {
  formatearMonto,
  navigation,
  useCondicionesDePago,
  useConsultarPago,
  useIrAPagarConMercadoPago,
} from '../../lib/mercadopago'
import { useMisEstudios } from '../../lib/presupuesto'
import { useConsultaAutomatica } from '../../lib/useConsultaAutomatica'
import { ResultadoDelPago } from './ResultadoDelPago'

/**
 * Antes de ir a pagar con Mercado Pago (M4-RF5): el importe, las cuotas y el medio de pago. Las
 * cuotas las elige y las maneja Mercado Pago. Al hacer clic, el checkout se abre en una pestaña
 * nueva y esta pantalla consulta el pago sola hasta que se aprueba o se rechaza.
 */
export default function PagoMercadoPagoPantalla() {
  const estudios = useMisEstudios()
  const [estudioId, setEstudioId] = useState<number | null>(null)

  // A study with a coverage in progress cannot be paid privately.
  const pagables = (estudios.data ?? []).filter(
    (e) => e.estado === 'Creado' && e.importe_usd !== null && e.cobertura === null,
  )
  const estudio = pagables.find((e) => e.id === (estudioId ?? pagables[0]?.id))
  const condiciones = useCondicionesDePago(estudio?.id)
  const pagar = useIrAPagarConMercadoPago()
  const consultar = useConsultarPago()
  const navigate = useNavigate()
  const { notify } = useToast()

  // The study whose checkout was opened in another tab; its payment is looked up automatically.
  const [esperando, setEsperando] = useState<{ estudioId: number; sesion: number } | null>(null)
  // True when the browser blocked the new tab and this tab is going to the checkout instead.
  const [redirigiendo, setRedirigiendo] = useState(false)
  // Studies whose approval was already announced: the auto-check and the button must not both toast.
  const avisados = useRef(new Set<number>())
  const enCurso = useRef(false)
  useEffect(() => {
    enCurso.current = consultar.isPending
  }, [consultar.isPending])

  // "Ya pagué": look the payment up in Mercado Pago when it did not send the patient back.
  const consultarPago = (id: number) =>
    consultar.mutate(id, {
      onSuccess: (pago) => {
        if (pago.resultado === 'aprobado' && !avisados.current.has(id)) {
          avisados.current.add(id)
          notify('Pago aprobado. Registramos tu pago.')
        }
      },
    })

  const resuelto =
    consultar.data?.resultado === 'aprobado' || consultar.data?.resultado === 'rechazado'
  useConsultaAutomatica({
    active: esperando !== null && !resuelto,
    session: esperando?.sesion ?? 0,
    check: () => {
      if (esperando && !enCurso.current) consultarPago(esperando.estudioId)
    },
  })

  // The tab is opened here, synchronously in the click, so the browser does not block it. It is
  // pointed at the checkout once the backend answers.
  const irAPagar = (id: number) => {
    const tab = navigation.openBlank()
    consultar.reset()
    pagar.mutate(id, {
      onSuccess: (checkout) => {
        if (tab) {
          tab.location.href = checkout.init_point
          setEsperando((actual) => ({ estudioId: id, sesion: (actual?.sesion ?? 0) + 1 }))
        } else {
          // Blocked: fall back to this tab.
          setRedirigiendo(true)
          navigation.go(checkout.init_point)
        }
      },
      onError: () => tab?.close(),
    })
  }

  return (
    <PageContainer>
      <PageHeader title="Pagar con Mercado Pago" reference="Escenarios 13 y 14 · M4-RF5">
        <p className="mt-1 text-sm text-muted">
          Pagás en el sitio de Mercado Pago y volvés acá. Si pagás con tarjeta de crédito, elegís
          las cuotas ahí.
        </p>
      </PageHeader>

      {estudios.isPending && <LoadingBlock label="Cargando tus estudios…" />}
      {estudios.isError && (
        <div className="space-y-3">
          <Alert kind="error">{errorMessage(estudios.error)}</Alert>
          <Button variant="secondary" onClick={() => void estudios.refetch()}>
            Reintentar
          </Button>
        </div>
      )}
      {consultar.data && (
        <div className="mb-6">
          <ResultadoDelPago
            pago={consultar.data}
            onReintentar={() => {
              consultar.reset()
              setEsperando(null)
            }}
            onConsultar={() => consultarPago(consultar.data.estudio_id)}
            consultando={consultar.isPending}
            onVerEstudios={() => navigate('/paciente/estudios')}
          />
        </div>
      )}
      {estudios.data && !estudio && !consultar.data && (
        <EmptyState>No tenés estudios para pagar con Mercado Pago.</EmptyState>
      )}

      {estudio && (
        <div className="space-y-6">
          {pagables.length > 1 && (
            <SelectField
              label="Estudio"
              value={estudio.id}
              onChange={(e) => {
                pagar.reset()
                consultar.reset()
                setEsperando(null)
                setEstudioId(Number(e.target.value))
              }}
            >
              {pagables.map((e) => (
                <option key={e.id} value={e.id}>
                  Estudio {e.id}
                </option>
              ))}
            </SelectField>
          )}

          <section
            aria-labelledby="pago-mp-titulo"
            className="space-y-4 rounded-card border border-hair bg-panel p-4 text-sm text-ink sm:p-6"
          >
            <h2 id="pago-mp-titulo" className="font-medium">
              Estudio {estudio.id}
            </h2>

            {condiciones.isPending && <LoadingBlock label="Calculando el importe…" />}
            {condiciones.isError && (
              <div className="space-y-3">
                <Alert kind="error">{errorMessage(condiciones.error)}</Alert>
                <Button variant="secondary" onClick={() => void condiciones.refetch()}>
                  Reintentar
                </Button>
              </div>
            )}

            {condiciones.data && (
              <>
                <div>
                  {condiciones.data.cupon && (
                    <>
                      <p>
                        Importe del presupuesto: <s>USD {condiciones.data.importe_original_usd}</s>
                      </p>
                      <p>Cupón {condiciones.data.cupon} aplicado.</p>
                    </>
                  )}
                  <p>
                    Importe a abonar:{' '}
                    <strong className="text-lg">USD {condiciones.data.importe_usd}</strong>
                  </p>
                  <p className="text-muted">Incluye la extracción y el turno.</p>
                  <p className="mt-2">
                    Mercado Pago te cobra{' '}
                    <strong>
                      {formatearMonto(condiciones.data.importe, condiciones.data.moneda)}
                    </strong>
                    .
                  </p>
                </div>

                <dl className="space-y-2 rounded-control bg-brand-soft p-3">
                  <div>
                    <dt className="font-medium">Cuotas</dt>
                    <dd>
                      Podés pagar en hasta {condiciones.data.cuotas_maximas} cuotas con tarjeta de
                      crédito. Elegís la cantidad al pagar en Mercado Pago.
                    </dd>
                  </div>
                  <div>
                    <dt className="font-medium">Medio de pago</dt>
                    <dd>Mercado Pago: tarjeta de crédito o de débito, o dinero en tu cuenta.</dd>
                  </div>
                </dl>

                <p className="text-muted">
                  ¿Tenés un cupón de descuento? Aplicalo antes en{' '}
                  <Link to="/paciente/pago" className="font-medium text-brand underline">
                    Pagar el estudio
                  </Link>
                  .
                </p>
              </>
            )}

            {pagar.isError && <Alert kind="error">{errorMessage(pagar.error)}</Alert>}

            <Button
              onClick={() => irAPagar(estudio.id)}
              loading={pagar.isPending || redirigiendo}
              disabled={!condiciones.data}
            >
              Pagar con Mercado Pago
            </Button>
            {redirigiendo && (
              <p role="status" className="text-sm text-muted">
                Te llevamos a Mercado Pago…
              </p>
            )}
            {esperando && !redirigiendo && !resuelto && (
              <p role="status" className="text-sm text-muted">
                Abrimos Mercado Pago en otra pestaña. Cuando pagues, volvé acá: consultamos tu pago
                solos.
              </p>
            )}

            <div className="space-y-3 border-t border-hair pt-4">
              <p className="text-muted">
                ¿Ya pagaste en Mercado Pago y no volviste a la plataforma? Consultá tu pago.
              </p>
              {consultar.isError && (
                <ErrorState
                  onRetry={() => consultarPago(estudio.id)}
                  retrying={consultar.isPending}
                  retryLabel="Reintentar la consulta"
                >
                  {errorMessage(consultar.error)}
                </ErrorState>
              )}
              <Button
                variant="secondary"
                onClick={() => consultarPago(estudio.id)}
                loading={consultar.isPending}
              >
                Ya pagué, consultar mi pago
              </Button>
              {consultar.isPending && (
                <p role="status" className="text-sm text-muted">
                  Consultando tu pago en Mercado Pago…
                </p>
              )}
            </div>
          </section>
        </div>
      )}
    </PageContainer>
  )
}
