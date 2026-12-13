import { api, API_URL, ApiError, json, SESSION_EXPIRED_EVENT } from './api'
import { clearSession, readSession } from './session'

const BASE_PATH = '/bioinformatica'

export type AnalysisOutcome = 'Negativo' | 'ConVariantes' | 'ADNInsuficiente'

export type VariantClassification = 'Patogénica' | 'Probablemente patogénica' | 'Benigna' | 'VUS'

export interface StudyGene {
  gene: string
  origin: 'patologia' | 'hallazgo_secundario' | 'manual'
  analysis_id?: number | null
}

export interface AvailableStudy {
  id: number
  state: string
  pompe_urgent: boolean
  secondary_findings: boolean
  state_changed_at: string
  genes: StudyGene[]
}

export interface RawData {
  id: number
  study_id: number
  file_path: string
  attached_by: string
  created_at: string
}

export interface Analysis {
  id: number
  study_id: number
  bioinformatician_id: string
  outcome: AnalysisOutcome | null
  started_at: string
  finished_at: string | null
}

export interface AnalysisVariant {
  id: number
  analysis_id: number
  gene: string
  variant: string
  classification: VariantClassification
  copies: number
}

export interface AnalysisDetail extends Analysis {
  genes: StudyGene[]
  variants: AnalysisVariant[]
  has_raw_data: boolean
  has_result: boolean
}

export interface AnalysisCompletion {
  analysis_id: number
  study_id: number
  outcome: AnalysisOutcome
  finished_at: string
  has_result: boolean
}

export interface StudyResult {
  study_id: number
  analysis_id: number
  outcome: 'Negativo' | 'ConVariantes'
  finished_at: string
  variants: AnalysisVariant[]
  has_result: boolean
}

export interface ResultAvailability {
  study_id: number
  has_result: boolean
}

async function authenticatedFileRequest(path: string, init?: RequestInit): Promise<Response> {
  const session = readSession()

  if (!session?.token) {
    throw new ApiError(
      401,
      'Debés iniciar sesión para realizar esta operación.',
      'invalid_session',
      [],
    )
  }

  const token = session.token
  const headers = new Headers(init?.headers)

  headers.set('Authorization', `Bearer ${token}`)

  const response = await fetch(`${API_URL}${path}`, {
    ...init,
    headers,
    cache: 'no-store',
  })

  if (readSession()?.token !== token) {
    throw new ApiError(
      401,
      'La sesión cambió durante la operación. Volvé a intentarlo.',
      'session_changed',
      [],
    )
  }

  if (!response.ok) {
    const body = await response.json().catch(() => ({}))

    if (readSession()?.token !== token) {
      throw new ApiError(
        401,
        'La sesión cambió durante la operación. Volvé a intentarlo.',
        'session_changed',
        [],
      )
    }

    if (response.status === 401 && body.code === 'invalid_session') {
      clearSession()
      window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT))
    }

    throw new ApiError(
      response.status,
      body.detalle ?? body.detail ?? response.statusText,
      body.code,
      body.errors ?? [],
    )
  }

  return response
}

function getDownloadFilename(contentDisposition: string | null, fallbackFilename: string): string {
  if (!contentDisposition) {
    return fallbackFilename
  }

  const encodedFilename = contentDisposition.match(/(?:^|;)\s*filename\*\s*=\s*UTF-8''([^;]+)/i)

  const regularFilename = contentDisposition.match(
    /(?:^|;)\s*filename\s*=\s*(?:"([^"]*)"|([^;]+))/i,
  )

  let filename = ''

  if (encodedFilename) {
    try {
      filename = decodeURIComponent(encodedFilename[1].trim())
    } catch {
      filename = ''
    }
  }

  if (!filename && regularFilename) {
    filename = (regularFilename[1] ?? regularFilename[2] ?? '').trim()
  }

  filename = filename.replace(/\\/g, '/').split('/').pop() ?? ''
  filename = Array.from(filename)
    .filter((character) => {
      const code = character.charCodeAt(0)
      return code >= 32 && code !== 127
    })
    .join('')
    .trim()

  if (!filename || filename === '.' || filename === '..') {
    return fallbackFilename
  }

  return filename
}

async function downloadFile(
  path: string,
  filename: string,
  useServerFilename = false,
): Promise<void> {
  const session = readSession()

  if (!session?.token) {
    throw new ApiError(
      401,
      'Debés iniciar sesión para descargar el archivo.',
      'invalid_session',
      [],
    )
  }

  const token = session.token
  const response = await authenticatedFileRequest(path)
  const blob = await response.blob()

  if (readSession()?.token !== token) {
    throw new ApiError(
      401,
      'La sesión cambió durante la descarga. Volvé a intentarlo.',
      'session_changed',
      [],
    )
  }

  if (blob.size === 0) {
    throw new ApiError(502, 'El archivo recibido está vacío. Volvé a intentarlo.', 'empty_file', [])
  }

  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')

  try {
    link.href = url
    link.download = useServerFilename
      ? getDownloadFilename(response.headers.get('Content-Disposition'), filename)
      : filename

    document.body.appendChild(link)
    link.click()
  } finally {
    link.remove()

    window.setTimeout(() => {
      URL.revokeObjectURL(url)
    }, 1000)
  }
}

export function listStudiesInTransit(): Promise<AvailableStudy[]> {
  return api<AvailableStudy[]>(`${BASE_PATH}/studies/in-transit`)
}

export async function uploadRawData(studyId: number, file: File): Promise<RawData> {
  const formData = new FormData()

  formData.append('file', file)

  const response = await authenticatedFileRequest(`${BASE_PATH}/studies/${studyId}/raw-data`, {
    method: 'POST',
    body: formData,
  })

  return response.json() as Promise<RawData>
}

export function listAvailableStudies(): Promise<AvailableStudy[]> {
  return api<AvailableStudy[]>(`${BASE_PATH}/studies/available`)
}

export function assignStudy(studyId: number): Promise<Analysis> {
  return api<Analysis>(`${BASE_PATH}/studies/${studyId}/assign`, { method: 'POST' })
}

export function listAssignedAnalyses(): Promise<Analysis[]> {
  return api<Analysis[]>(`${BASE_PATH}/analyses`)
}

export function getAnalysis(analysisId: number): Promise<AnalysisDetail> {
  return api<AnalysisDetail>(`${BASE_PATH}/analyses/${analysisId}`)
}

export function downloadRawData(analysisId: number, studyId: number): Promise<void> {
  return downloadFile(
    `${BASE_PATH}/analyses/${analysisId}/raw-data`,
    `datos-crudos-estudio-${studyId}.bin`,
    true,
  )
}

export function registerVariant(
  analysisId: number,
  gene: string,
  variant: string,
  copies: number,
): Promise<AnalysisVariant> {
  return api<AnalysisVariant>(`${BASE_PATH}/analyses/${analysisId}/variants`, {
    method: 'POST',
    ...json({ gene, variant, copies }),
  })
}

export async function removeVariant(analysisId: number, variantId: number): Promise<void> {
  await authenticatedFileRequest(`${BASE_PATH}/analyses/${analysisId}/variants/${variantId}`, {
    method: 'DELETE',
  })
}

export function completeAnalysis(
  analysisId: number,
  outcome: AnalysisOutcome,
): Promise<AnalysisCompletion> {
  return api<AnalysisCompletion>(`${BASE_PATH}/analyses/${analysisId}/complete`, {
    method: 'POST',
    ...json({ outcome }),
  })
}

export function getPhysicianResult(studyId: number): Promise<StudyResult> {
  return api<StudyResult>(`${BASE_PATH}/physician/studies/${studyId}/result`)
}

export function downloadPhysicianResult(studyId: number): Promise<void> {
  return downloadFile(
    `${BASE_PATH}/physician/studies/${studyId}/result/pdf`,
    `resultado-estudio-${studyId}.pdf`,
  )
}

export function getPatientResultAvailability(studyId: number): Promise<ResultAvailability> {
  return api<ResultAvailability>(`${BASE_PATH}/patient/studies/${studyId}/result`)
}

export function downloadPatientResult(studyId: number): Promise<void> {
  return downloadFile(
    `${BASE_PATH}/patient/studies/${studyId}/result/pdf`,
    `resultado-estudio-${studyId}.pdf`,
  )
}

export interface CatalogVariant {
  variant: string
  gene: string
  hgvs_c: string
  protein: string | null
  classification: VariantClassification
}

export interface VariantCatalog {
  items: CatalogVariant[]
  total: number
  limit: number
  offset: number
}

export function getVariantCatalog(
  analysisId: number,
  gene: string,
  search = '',
  offset = 0,
  limit = 50,
): Promise<VariantCatalog> {
  const params = new URLSearchParams({
    gene,
    search,
    offset: String(offset),
    limit: String(limit),
  })

  return api<VariantCatalog>(`${BASE_PATH}/analyses/${analysisId}/variant-catalog?${params}`)
}

export interface ReanalysisPathology {
  code: string
  name: string
}

export interface ReanalysisPreview {
  study_id: number
  pathology_code: string
  pathology_name: string
  candidate_genes: string[]
  analyzed_genes: string[]
  pending_genes: string[]
  excluded_genes: string[]
  can_request: boolean
  has_pending_request: boolean
}

export interface ReanalysisRequest {
  id: number
  study_id: number
  original_analysis_id: number
  requested_by: string
  pathology_code: string
  pathology_name: string
  candidate_genes: string[]
  excluded_genes: string[]
  pending_genes: string[]
  status: 'PendingDefinition'
  requested_at: string
  uses_existing_raw_data: boolean
  payment_required: boolean | null
}

export function listReanalysisPathologies(): Promise<ReanalysisPathology[]> {
  return api<ReanalysisPathology[]>(`${BASE_PATH}/physician/reanalysis/pathologies`)
}

export function previewReanalysis(
  studyId: number,
  pathologyCode: string,
): Promise<ReanalysisPreview> {
  return api<ReanalysisPreview>(`${BASE_PATH}/physician/studies/${studyId}/reanalysis/preview`, {
    method: 'POST',
    ...json({
      pathology_code: pathologyCode,
    }),
  })
}

export function requestReanalysis(
  studyId: number,
  pathologyCode: string,
): Promise<ReanalysisRequest> {
  return api<ReanalysisRequest>(`${BASE_PATH}/physician/studies/${studyId}/reanalysis`, {
    method: 'POST',
    ...json({
      pathology_code: pathologyCode,
    }),
  })
}

export function getReanalysisRequest(studyId: number): Promise<ReanalysisRequest | null> {
  return api<ReanalysisRequest | null>(`${BASE_PATH}/physician/studies/${studyId}/reanalysis`)
}
