import { useCallback, useEffect, useState } from 'react'
import { api, ApiError, json } from '../../lib/api'
import { Button } from '../../components/Button'
import { Modal } from '../../components/Modal'
import { LoadingRows } from '../../components/Skeleton'
import { PageHeader } from '../../components/PageHeader'
import { Alert } from '../../components/Alert'
import { FIELD_CLASS } from '../../components/TextField'
import { TD_CLASS, TH_CLASS } from '../../components/Table'

type AvailableStudy = {
  id: number
  batch_id: number
  state: string
  pompe_urgent: boolean
  arrived_at: string
  pathology: string
}

type StudyGenes = {
  study_id: number
  pathology: string
  genes: string[]
  simulated: boolean
}

type StudyAssignment = {
  study_id: number
  batch_id: number
  analyst_id: string
  analyst_name: string
  assigned_at: string
  state: string
}

const ANALYSTS = [
  { id: 'analyst-1', name: 'Bioinformático de prueba 1' },
  { id: 'analyst-2', name: 'Bioinformático de prueba 2' },
]

function formatDate(value: string): string {
  return new Date(value).toLocaleString('es-AR')
}

export default function EstudiosDisponiblesPantalla() {
  const [studies, setStudies] = useState<AvailableStudy[]>([])
  const [assignedStudies, setAssignedStudies] = useState<StudyAssignment[]>([])

  const [analystId, setAnalystId] = useState('analyst-1')
  const [selectedStudy, setSelectedStudy] = useState<AvailableStudy | null>(null)
  const [genes, setGenes] = useState<StudyGenes | null>(null)

  const [isLoading, setIsLoading] = useState(true)
  const [isLoadingGenes, setIsLoadingGenes] = useState(false)
  const [isTaking, setIsTaking] = useState(false)

  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  // `isActive` lets the effect ignore the answer when the analyst changed or the screen is gone.
  const loadStudies = useCallback(
    async (selectedAnalyst: string, isActive: () => boolean = () => true) => {
      try {
        const [available, assigned] = await Promise.all([
          api<AvailableStudy[]>('/bioinformatics/studies/available'),
          api<StudyAssignment[]>(
            `/bioinformatics/studies/assigned?analyst_id=${encodeURIComponent(selectedAnalyst)}`,
          ),
        ])

        if (!isActive()) return
        setStudies(available)
        setAssignedStudies(assigned)
        setError('')
      } catch {
        if (isActive()) setError('No se pudieron consultar los estudios.')
      } finally {
        if (isActive()) setIsLoading(false)
      }
    },
    [],
  )

  useEffect(() => {
    let active = true

    async function start() {
      await loadStudies(analystId, () => active)
    }

    void start()

    return () => {
      active = false
    }
  }, [analystId, loadStudies])

  async function openStudy(study: AvailableStudy) {
    setSelectedStudy(study)
    setGenes(null)
    setError('')
    setSuccess('')
    setIsLoadingGenes(true)

    try {
      const result = await api<StudyGenes>(`/bioinformatics/studies/${study.id}/genes`)

      setGenes(result)
    } catch (caughtError) {
      setSelectedStudy(null)

      if (caughtError instanceof ApiError) {
        setError(caughtError.message)
      } else {
        setError('No se pudo consultar la lista de genes.')
      }

      await loadStudies(analystId)
    } finally {
      setIsLoadingGenes(false)
    }
  }

  async function handleTakeStudy() {
    if (!selectedStudy || isTaking) return

    setIsTaking(true)
    setError('')
    setSuccess('')

    try {
      const result = await api<StudyAssignment>(
        `/bioinformatics/studies/${selectedStudy.id}/take`,
        {
          method: 'POST',
          ...json({ analyst_id: analystId }),
        },
      )

      setSelectedStudy(null)
      setGenes(null)

      await loadStudies(analystId)

      setSuccess(
        `El estudio #${result.study_id} fue asignado correctamente a ${result.analyst_name}.`,
      )
    } catch (caughtError) {
      setSelectedStudy(null)
      setGenes(null)

      if (caughtError instanceof ApiError) {
        setError(caughtError.message)
      } else {
        setError('No se pudo tomar el estudio.')
      }

      await loadStudies(analystId)
    } finally {
      setIsTaking(false)
    }
  }

  return (
    <section className="space-y-6">
      <PageHeader
        title="Estudios disponibles"
        description="Consultá los estudios recibidos desde Corea y seleccioná uno para comenzar su análisis."
        actions={
          <Button
            variant="secondary"
            disabled={isLoading || isTaking}
            onClick={() => {
              setIsLoading(true)
              void loadStudies(analystId)
            }}
          >
            Actualizar
          </Button>
        }
      />

      <div className="max-w-sm rounded-card border border-hair bg-panel shadow-card p-4">
        <label htmlFor="analyst-selector" className="block text-sm font-medium">
          Bioinformático de prueba
        </label>

        <select
          id="analyst-selector"
          value={analystId}
          disabled={isTaking}
          onChange={(event) => {
            setAnalystId(event.target.value)
            setSelectedStudy(null)
            setGenes(null)
            setError('')
            setSuccess('')
            setIsLoading(true)
          }}
          className={FIELD_CLASS}
        >
          {ANALYSTS.map((analyst) => (
            <option key={analyst.id} value={analyst.id}>
              {analyst.name}
            </option>
          ))}
        </select>

        <p className="mt-2 text-xs text-muted">
          Selector disponible únicamente para probar la asignación entre distintos usuarios.
        </p>
      </div>

      {error && <Alert kind="error">{error}</Alert>}

      {success && <Alert kind="success">{success}</Alert>}

      <div className="space-y-4">
        <h2 className="text-lg font-semibold">Pendientes de asignación</h2>

        {isLoading ? (
          <LoadingRows rows={3} label="Cargando estudios..." />
        ) : studies.length === 0 ? (
          <div className="rounded-card border border-hair bg-panel shadow-card p-5">
            No hay estudios disponibles para tomar.
          </div>
        ) : (
          <div className="overflow-x-auto rounded-card border border-hair bg-panel shadow-card">
            <table className="w-full text-left text-sm">
              <thead>
                <tr>
                  <th className={TH_CLASS}>Estudio</th>
                  <th className={TH_CLASS}>Lote</th>
                  <th className={TH_CLASS}>Prioridad</th>
                  <th className={TH_CLASS}>Llegada</th>
                  <th className={TH_CLASS}>Acción</th>
                </tr>
              </thead>

              <tbody>
                {studies.map((study) => (
                  <tr key={study.id} className="border-t">
                    <td className={`${TD_CLASS} font-medium`}>#{study.id}</td>
                    <td className={TD_CLASS}>#{study.batch_id}</td>
                    <td className={TD_CLASS}>
                      {study.pompe_urgent ? (
                        <span className="font-semibold text-error">Pompe urgente</span>
                      ) : (
                        'Normal'
                      )}
                    </td>
                    <td className={TD_CLASS}>{formatDate(study.arrived_at)}</td>
                    <td className={TD_CLASS}>
                      <Button
                        variant="secondary"

                        onClick={() => void openStudy(study)}
                      >
                        Ver genes y tomar
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="space-y-4">
        <h2 className="text-lg font-semibold">Mis estudios asignados</h2>

        {assignedStudies.length === 0 ? (
          <div className="rounded-card border border-hair bg-panel shadow-card p-5 text-sm">
            Este bioinformático todavía no tiene estudios asignados.
          </div>
        ) : (
          <div className="overflow-x-auto rounded-card border border-hair bg-panel shadow-card">
            <table className="w-full text-left text-sm">
              <thead>
                <tr>
                  <th className={TH_CLASS}>Estudio</th>
                  <th className={TH_CLASS}>Lote</th>
                  <th className={TH_CLASS}>Estado</th>
                  <th className={TH_CLASS}>Asignado el</th>
                </tr>
              </thead>

              <tbody>
                {assignedStudies.map((assignment) => (
                  <tr key={assignment.study_id} className="border-t">
                    <td className={`${TD_CLASS} font-medium`}>#{assignment.study_id}</td>
                    <td className={TD_CLASS}>#{assignment.batch_id}</td>
                    <td className={TD_CLASS}>En análisis</td>
                    <td className={TD_CLASS}>{formatDate(assignment.assigned_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <Modal
        open={Boolean(selectedStudy)}
        title={selectedStudy ? `Estudio #${selectedStudy.id}` : ''}
        dismissible={!isTaking}
        onClose={() => {
          setSelectedStudy(null)
          setGenes(null)
        }}
        actions={
          <>
            <Button
              variant="secondary"

              disabled={isTaking}
              onClick={() => {
                setSelectedStudy(null)
                setGenes(null)
              }}
            >
              Cancelar
            </Button>

            <Button
              disabled={isTaking || isLoadingGenes || !genes}
              onClick={() => void handleTakeStudy()}
            >
              {isTaking ? 'Asignando...' : 'Confirmar asignación'}
            </Button>
          </>
        }
      >
        {selectedStudy && (
          <div className="space-y-3">
            <p className="text-sm">
              <strong>Patología sospechada:</strong> {selectedStudy.pathology}
            </p>

            {selectedStudy.pompe_urgent && (
              <p className="font-semibold text-error">Prioridad Pompe urgente</p>
            )}

            <h3 className="font-semibold">Genes para el análisis</h3>

            {isLoadingGenes ? (
              <p className="text-sm">Consultando genes...</p>
            ) : genes ? (
              <div className="space-y-3">
                <ul className="list-inside list-disc text-sm">
                  {genes.genes.map((gene) => (
                    <li key={gene}>{gene}</li>
                  ))}
                </ul>

                <p className="rounded-lg bg-warn-soft p-3 text-xs text-warn">
                  Lista generada por un simulador. No representa una recomendación clínica.
                </p>
              </div>
            ) : (
              <p className="text-sm">No se pudo obtener la lista de genes.</p>
            )}

            <p className="text-sm text-muted">
              Si confirmás, el estudio quedará asignado a{' '}
              <strong>{ANALYSTS.find((analyst) => analyst.id === analystId)?.name}</strong> y dejará
              de estar disponible para otros bioinformáticos.
            </p>
          </div>
        )}
      </Modal>
    </section>
  )
}
