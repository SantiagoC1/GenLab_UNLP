import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Alert } from '../../components/Alert'
import { ErrorState } from '../../components/ErrorState'
import { Button } from '../../components/Button'
import { FileField } from '../../components/FileField'
import { SelectField } from '../../components/SelectField'
import { api, errorMessage } from '../../lib/api'
import { MIS_ESTUDIOS_KEY, useMisEstudios } from '../../lib/presupuesto'
import { LoadingRows } from '../../components/Skeleton'
import { PageHeader } from '../../components/PageHeader'

interface DemandaEnviada {
  estudio_id: number
  demanda_nombre: string
  administrativo_avisado: boolean
}

function esPdf(archivo: File): boolean {
  return archivo.type === 'application/pdf' || archivo.name.toLowerCase().endsWith('.pdf')
}

export default function DemandaPantalla() {
  const queryClient = useQueryClient()
  const estudios = useMisEstudios()
  const [estudioId, setEstudioId] = useState<number | null>(null)
  const [archivo, setArchivo] = useState<File | null>(null)
  const [errorArchivo, setErrorArchivo] = useState<string | null>(null)

  const enviar = useMutation({
    mutationFn: (datos: { estudio: number; archivo: File }) =>
      api<DemandaEnviada>(`/presupuesto_pago/mis-estudios/${datos.estudio}/demanda`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/pdf',
          'X-Nombre-Archivo': encodeURIComponent(datos.archivo.name),
        },
        body: datos.archivo,
      }),
    onSuccess: () => {
      setArchivo(null)
      return queryClient.invalidateQueries({ queryKey: MIS_ESTUDIOS_KEY })
    },
  })

  const rechazados = (estudios.data ?? []).filter((e) => e.estado === 'Rechazado')
  const estudio = rechazados.find((e) => e.id === (estudioId ?? rechazados[0]?.id))
  const cobertura = estudio?.cobertura

  return (
    <section>
      <PageHeader
        title="Solicitar la reautorización con una demanda"
        reference="Escenario 19 · M4-RF8"
      />

      <div className="mt-4 space-y-3">
        {estudios.isPending && <LoadingRows rows={3} label="Cargando…" />}
        {estudios.isError && (
          <ErrorState onRetry={() => void estudios.refetch()} retrying={estudios.isFetching}>
            {errorMessage(estudios.error)}
          </ErrorState>
        )}
        {enviar.isError && <Alert kind="error">{errorMessage(enviar.error)}</Alert>}
        {enviar.isSuccess && (
          <Alert kind="success">
            Recibimos tu demanda ({enviar.data.demanda_nombre}). El laboratorio la va a revisar y
            vas a recibir un aviso con la respuesta.
          </Alert>
        )}
      </div>

      {estudios.data && !estudio && (
        <p className="mt-4 text-sm text-muted">No tenés estudios Rechazados.</p>
      )}

      {estudio && cobertura && (
        <div className="mt-6 max-w-lg space-y-4 text-sm">
          {rechazados.length > 1 && (
            <SelectField
              label="Estudio"
              value={estudio.id}
              onChange={(e) => {
                setEstudioId(Number(e.target.value))
                enviar.reset()
              }}
            >
              {rechazados.map((e) => (
                <option key={e.id} value={e.id}>
                  Estudio {e.id}
                </option>
              ))}
            </SelectField>
          )}
          <div className="rounded-card border border-hair bg-panel shadow-card p-4">
            <p>
              La obra social <strong>{cobertura.obra_social}</strong> rechazó el estudio{' '}
              {estudio.id}.
            </p>
            <p className="mt-2 text-muted">Motivo del rechazo</p>
            <p className="font-medium text-ink">{cobertura.motivo_rechazo}</p>
          </div>

          {cobertura.demanda_enviada ? (
            <Alert kind="info">
              Ya enviaste la demanda ({cobertura.demanda_nombre}). El estudio sigue Rechazado hasta
              que el laboratorio registre la nueva respuesta de la obra social.
            </Alert>
          ) : (
            <form
              className="space-y-3"
              onSubmit={(event) => {
                event.preventDefault()
                if (archivo) enviar.mutate({ estudio: estudio.id, archivo })
              }}
            >
              <FileField
                label="PDF de la demanda"
                hint="Solo se aceptan archivos PDF."
                error={errorArchivo ?? undefined}
                accept="application/pdf"
                disabled={enviar.isPending}
                onChange={(e) => {
                  const elegido = e.target.files?.[0] ?? null
                  enviar.reset()
                  if (elegido && !esPdf(elegido)) {
                    setArchivo(null)
                    setErrorArchivo('Solo se aceptan archivos PDF.')
                    return
                  }
                  setErrorArchivo(null)
                  setArchivo(elegido)
                }}
              />
              <Button
                type="submit"
                loading={enviar.isPending}
                disabled={!archivo}
                disabledReason="Elegí el PDF de la demanda para poder pedir la reautorización."
              >
                Pedir la reautorización
              </Button>
            </form>
          )}
        </div>
      )}
    </section>
  )
}
