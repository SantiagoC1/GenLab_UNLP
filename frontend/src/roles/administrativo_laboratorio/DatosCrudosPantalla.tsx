import { useRef, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { errorMessage } from '../../lib/api'
import {
  listStudiesInTransit,
  uploadRawData,
} from '../../lib/bioinformatics'
import { Button } from '../../components/Button'
import { Modal } from '../../components/Modal'
import { Alert } from '../../components/Alert'
import { ErrorState } from '../../components/ErrorState'
import { EmptyState } from '../../components/EmptyState'
import { Card } from '../../components/Card'
import { LoadingRows } from '../../components/Skeleton'
import { PageHeader } from '../../components/PageHeader'
import { FIELD_CLASS } from '../../components/TextField'

export default function DatosCrudosPantalla() {
  const queryClient = useQueryClient()
  const fileInput = useRef<HTMLInputElement>(null)
  const uploadLock = useRef(false)

  const [selectedStudyId, setSelectedStudyId] = useState('')
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [isModalOpen, setIsModalOpen] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  const studies = useQuery({
    queryKey: ['bioinformatics', 'studies-in-transit'],
    queryFn: listStudiesInTransit,
    retry: false,
  })

  const selectedStudy = studies.data?.find(
    (study) => study.id === Number(selectedStudyId),
  )

  const upload = useMutation({
    mutationFn: ({
      studyId,
      file,
    }: {
      studyId: number
      file: File
    }) => uploadRawData(studyId, file),

    onSuccess: (result) => {
      setIsModalOpen(false)
      setSelectedStudyId('')
      resetFile()

      queryClient.setQueryData<
        Awaited<ReturnType<typeof listStudiesInTransit>>
      >(
        ['bioinformatics', 'studies-in-transit'],
        (current) =>
          current?.filter((study) => study.id !== result.study_id),
      )

      setSuccess(
        `Los datos crudos del estudio #${result.study_id} ` +
          'se cargaron correctamente. El estudio quedó ' +
          'disponible para Bioinformática.',
      )

      void queryClient.invalidateQueries({
        queryKey: ['bioinformatics'],
      })

      void queryClient.invalidateQueries({
        queryKey: ['studies'],
      })
    },

    onError: (caughtError) => {
      setIsModalOpen(false)
      setError(errorMessage(caughtError))

      void queryClient.invalidateQueries({
        queryKey: ['bioinformatics', 'studies-in-transit'],
      })
    },

    onSettled: () => {
      uploadLock.current = false
    },
  })

  function resetFile() {
    setSelectedFile(null)

    if (fileInput.current) {
      fileInput.current.value = ''
    }
  }

  function handleStudyChange(value: string) {
    setSelectedStudyId(value)
    resetFile()
    setError('')
    setSuccess('')
  }

  function handleFileChange(
    event: React.ChangeEvent<HTMLInputElement>,
  ) {
    setSelectedFile(event.target.files?.[0] ?? null)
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

  function handleUpload() {
    if (
      !selectedStudy ||
      !selectedFile ||
      selectedFile.size === 0 ||
      uploadLock.current
    ) {
      return
    }

    uploadLock.current = true
    setError('')
    setSuccess('')

    upload.mutate({
      studyId: selectedStudy.id,
      file: selectedFile,
    })
  }

  return (
    <section className="space-y-6">
      <PageHeader
        title="Cargar datos crudos de un estudio"
        description="Adjuntá los datos recibidos desde Corea a un estudio que se encuentre en viaje a Corea."
        actions={
          <Button
            variant="secondary"
            disabled={studies.isFetching || upload.isPending}
            onClick={() => void studies.refetch()}
          >
            Actualizar
          </Button>
        }
      />

      {error && <Alert kind="error">{error}</Alert>}

      {success && <Alert kind="success">{success}</Alert>}

      {studies.isPending ? (
        <LoadingRows rows={3} label="Cargando estudios..." />
      ) : studies.isError ? (
        <ErrorState
          retrying={studies.isFetching}
          onRetry={() => void studies.refetch()}
        >
          {errorMessage(studies.error)}
        </ErrorState>
      ) : studies.data.length === 0 ? (
        <EmptyState>
          <p className="font-medium text-ink">
            No hay estudios pendientes de carga.
          </p>

          <p className="mt-1">
            Los estudios aparecerán aquí cuando FedEx haya
            confirmado el retiro de sus lotes.
          </p>
        </EmptyState>
      ) : (
        <Card className="max-w-2xl space-y-5">
          <div>
            <label
              htmlFor="raw-data-study"
              className="block text-sm font-medium"
            >
              Estudio
            </label>

            <select
              id="raw-data-study"
              value={selectedStudyId}
              disabled={upload.isPending}
              onChange={(event) =>
                handleStudyChange(event.target.value)
              }
              className={FIELD_CLASS}
            >
              <option value="">Seleccioná un estudio</option>

              {studies.data.map((study) => (
                <option key={study.id} value={study.id}>
                  Estudio #{study.id}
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
                  <strong>Estado actual:</strong> En viaje a Corea
                </p>

                <p>
                  <strong>Genes solicitados:</strong>{' '}
                  {selectedStudy.genes
                    .map((item) => item.gene)
                    .join(', ') || 'No registrados'}
                </p>

                {selectedStudy.pompe_urgent && (
                  <p className="font-semibold text-error">
                    Prioridad Pompe urgente
                  </p>
                )}
              </div>

              <div>
                <label
                  htmlFor="raw-data-file"
                  className="block text-sm font-medium"
                >
                  Archivo de datos crudos
                </label>

                <input
                  ref={fileInput}
                  id="raw-data-file"
                  type="file"
                  disabled={upload.isPending}
                  onChange={handleFileChange}
                  className="mt-2 block w-full cursor-pointer rounded-control bg-panel-2/3 p-3 text-sm transition-colors duration-150 enabled:hover:bg-panel-2/90 disabled:cursor-not-allowed disabled:opacity-50"
                />

                <p className="mt-2 text-xs text-muted">
                  Seleccioná el archivo recibido desde Corea
                  correspondiente a este estudio.
                </p>
              </div>

              {selectedFile && (
                <div className="rounded-control bg-panel-2 p-3 text-sm">
                  <p>
                    <strong>Archivo:</strong> {selectedFile.name}
                  </p>

                  <p>
                    <strong>Tamaño:</strong>{' '}
                    {selectedFile.size.toLocaleString('es-AR')} bytes
                  </p>
                </div>
              )}

              <Button
                disabled={
                  !selectedFile ||
                  selectedFile.size === 0 ||
                  upload.isPending
                }
                onClick={openConfirmation}
              >
                Cargar datos crudos
              </Button>
            </>
          )}
        </Card>
      )}

      <Modal
        open={
          isModalOpen &&
          Boolean(selectedStudy && selectedFile)
        }
        title="Confirmar carga de datos crudos"
        dismissible={!upload.isPending}
        onClose={() => setIsModalOpen(false)}
        actions={
          <>
            <Button
              variant="secondary"
              disabled={upload.isPending}
              onClick={() => setIsModalOpen(false)}
            >
              Cancelar
            </Button>

            <Button
              loading={upload.isPending}
              onClick={handleUpload}
            >
              {upload.isPending
                ? 'Cargando...'
                : 'Confirmar carga'}
            </Button>
          </>
        }
      >
        {selectedStudy && selectedFile && (
          <div className="space-y-3">
            <p>
              ¿Confirmás que el archivo{' '}
              <strong>{selectedFile.name}</strong> corresponde
              al estudio <strong>#{selectedStudy.id}</strong>?
            </p>

            <p>
              Al confirmar, el estudio pasará a
              «En el área de bioinformática».
            </p>
          </div>
        )}
      </Modal>
    </section>
  )
}