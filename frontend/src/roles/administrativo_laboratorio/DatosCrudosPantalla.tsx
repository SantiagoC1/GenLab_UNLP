import { useCallback, useEffect, useState } from 'react'
import { api, ApiError } from '../../lib/api'
import { Button } from '../../components/Button'
import { Modal } from '../../components/Modal'
import { Alert } from '../../components/Alert'
import { ErrorState } from '../../components/ErrorState'
import { EmptyState } from '../../components/EmptyState'
import { Card } from '../../components/Card'
import { LoadingRows } from '../../components/Skeleton'
import { PageHeader } from '../../components/PageHeader'
import { FIELD_CLASS } from '../../components/TextField'

type PendingStudy = {
  id: number
  batch_id: number
  state: string
  pompe_urgent: boolean
}

type UploadResponse = {
  study_id: number
  state: string
  filename: string
  file_size: number
  uploaded_at: string
  notification_status: string
}

export default function DatosCrudosPantalla() {
  const [studies, setStudies] = useState<PendingStudy[]>([])
  const [selectedStudyId, setSelectedStudyId] = useState('')
  const [selectedFile, setSelectedFile] = useState<File | null>(null)

  const [isLoading, setIsLoading] = useState(true)
  const [isUploading, setIsUploading] = useState(false)
  const [isModalOpen, setIsModalOpen] = useState(false)

  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  // `isActive` lets the effect ignore the answer when the screen is gone.
  const loadStudies = useCallback(async (isActive: () => boolean = () => true) => {
    try {
      const result = await api<PendingStudy[]>('/bioinformatics/raw-data/pending')

      if (!isActive()) return
      setStudies(result)
      setError('')
    } catch {
      if (isActive()) setError('No se pudieron consultar los estudios pendientes.')
    } finally {
      if (isActive()) setIsLoading(false)
    }
  }, [])

  useEffect(() => {
    let active = true

    async function start() {
      await loadStudies(() => active)
    }

    void start()

    return () => {
      active = false
    }
  }, [loadStudies])

  const selectedStudy = studies.find((study) => study.id === Number(selectedStudyId))

  function handleFileChange(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0] ?? null
    setSelectedFile(file)
    setError('')
    setSuccess('')
  }

  function openConfirmation() {
    if (!selectedStudy) {
      setError('Seleccioná un estudio.')
      return
    }

    if (!selectedFile) {
      setError('Seleccioná un archivo de datos crudos.')
      return
    }

    if (selectedFile.size === 0) {
      setError('El archivo no puede estar vacío.')
      return
    }

    setError('')
    setIsModalOpen(true)
  }

  async function handleUpload() {
    if (!selectedStudy || !selectedFile || isUploading) {
      return
    }

    setIsUploading(true)
    setError('')
    setSuccess('')

    try {
      const result = await api<UploadResponse>(
        `/bioinformatics/studies/${selectedStudy.id}/raw-data`,
        {
          method: 'POST',
          headers: {
            'Content-Type': 'application/octet-stream',
            'X-File-Name': selectedFile.name,
          },
          body: selectedFile,
        },
      )

      setIsModalOpen(false)
      setSelectedStudyId('')
      setSelectedFile(null)

      const fileInput = document.getElementById('raw-data-file') as HTMLInputElement | null

      if (fileInput) {
        fileInput.value = ''
      }

      await loadStudies()

      setSuccess(
        `Los datos crudos del estudio #${result.study_id} ` +
          'se cargaron correctamente. El estudio quedó ' +
          'disponible para Bioinformática. ' +
          'El aviso por correo fue simulado.',
      )
    } catch (caughtError) {
      setIsModalOpen(false)

      if (caughtError instanceof ApiError) {
        setError(caughtError.message)
      } else {
        setError('No se pudo cargar el archivo.')
      }
    } finally {
      setIsUploading(false)
    }
  }

  return (
    <section className="space-y-6">
      <PageHeader
        title="Cargar datos crudos de un estudio"
        description="Adjuntá los datos recibidos desde Corea a un estudio que se encuentre en viaje a Corea."
        actions={
          <Button
            variant="secondary"
            disabled={isLoading || isUploading}
            onClick={() => {
              setIsLoading(true)
              void loadStudies()
            }}
          >
            Actualizar
          </Button>
        }
      />

      {error && (
        <ErrorState
          retrying={isLoading}
          onRetry={() => {
            setIsLoading(true)
            void loadStudies()
          }}
        >
          {error}
        </ErrorState>
      )}

      {success && <Alert kind="success">{success}</Alert>}

      {isLoading ? (
        <LoadingRows rows={3} label="Cargando estudios..." />
      ) : studies.length === 0 ? (
        <EmptyState>
          <p className="font-medium text-ink">No hay estudios pendientes de carga.</p>
          <p className="mt-1">
            Los estudios aparecerán aquí cuando FedEx haya confirmado el retiro de sus lotes.
          </p>
        </EmptyState>
      ) : (
        <Card className="max-w-2xl space-y-5">
          <div>
            <label htmlFor="raw-data-study" className="block text-sm font-medium">
              Estudio
            </label>

            <select
              id="raw-data-study"
              value={selectedStudyId}
              disabled={isUploading}
              onChange={(event) => {
                setSelectedStudyId(event.target.value)
                setSelectedFile(null)
                setError('')
                setSuccess('')

                const fileInput = document.getElementById(
                  'raw-data-file',
                ) as HTMLInputElement | null

                if (fileInput) {
                  fileInput.value = ''
                }
              }}
              className={FIELD_CLASS}
            >
              <option value="">Seleccioná un estudio</option>

              {studies.map((study) => (
                <option key={study.id} value={study.id}>
                  Estudio #{study.id} — Lote #{study.batch_id}
                  {study.pompe_urgent ? ' — Pompe urgente' : ''}
                </option>
              ))}
            </select>
          </div>

          {selectedStudy && (
            <>
              <div className="space-y-2 rounded-lg bg-panel-2 p-4 text-sm">
                <p>
                  <strong>Estudio:</strong> #{selectedStudy.id}
                </p>
                <p>
                  <strong>Lote de origen:</strong> #{selectedStudy.batch_id}
                </p>
                <p>
                  <strong>Estado actual:</strong> En viaje a Corea
                </p>

                {selectedStudy.pompe_urgent && (
                  <p className="font-semibold text-error">Prioridad Pompe urgente</p>
                )}
              </div>

              <div>
                <label htmlFor="raw-data-file" className="block text-sm font-medium">
                  Archivo de datos crudos
                </label>

                <input
                  id="raw-data-file"
                  type="file"
                  disabled={isUploading}
                  onChange={handleFileChange}
                  className="mt-2 block w-full rounded-control bg-panel-2 p-3 text-sm"
                />

                <p className="mt-2 text-xs text-muted">
                  Seleccioná el archivo recibido desde Corea correspondiente a este estudio.
                </p>
              </div>

              {selectedFile && (
                <div className="rounded-control bg-panel-2 p-3 text-sm">
                  <p>
                    <strong>Archivo:</strong> {selectedFile.name}
                  </p>
                  <p>
                    <strong>Tamaño:</strong> {selectedFile.size.toLocaleString('es-AR')} bytes
                  </p>
                </div>
              )}

              <Button
                disabled={!selectedFile || selectedFile.size === 0 || isUploading}
                onClick={openConfirmation}
              >
                Cargar datos crudos
              </Button>
            </>
          )}
        </Card>
      )}

      <Modal
        open={isModalOpen && Boolean(selectedStudy && selectedFile)}
        title="Confirmar carga de datos crudos"
        dismissible={!isUploading}
        onClose={() => setIsModalOpen(false)}
        actions={
          <>
            <Button
              variant="secondary"
              disabled={isUploading}
              onClick={() => setIsModalOpen(false)}
            >
              Cancelar
            </Button>
            <Button loading={isUploading} onClick={() => void handleUpload()}>
              {isUploading ? 'Cargando...' : 'Confirmar carga'}
            </Button>
          </>
        }
      >
        {selectedStudy && selectedFile && (
          <div className="space-y-3">
            <p>
              ¿Confirmás que el archivo <strong>{selectedFile.name}</strong> corresponde al estudio{' '}
              <strong>#{selectedStudy.id}</strong>?
            </p>
            <p>Al confirmar, el estudio pasará a «En el área de bioinformática».</p>
          </div>
        )}
      </Modal>
    </section>
  )
}
