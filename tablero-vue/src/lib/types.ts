export interface Metrics {
  studies: number
  budget_usd: number
  collected_usd: number
  coupon_discount_usd: number
  avg_days_to_result: number | null
  rejection_rate: number | null
  resampling_rate: number | null
  pompe_urgent: number
  avg_genes: number | null
}

export interface Group extends Metrics {
  key: string
  label: string
}

export interface GroupedOut {
  group_by: string
  groups: Group[]
}

export interface Option {
  id: string
  name: string
}

export interface FiltersOut {
  doctors: Option[]
  pathologies: Option[]
}

export interface StudyDetail {
  study_id: number
  request_date: string
  patient: string
  doctor: string
  pathologies: string[]
  insurer: string
  state: string
  budget_usd: number
  collected_usd: number
  days_request_to_result: number | null
}

export interface DetailOut {
  total: number
  items: StudyDetail[]
}

export interface Filters {
  since: string
  until: string
  doctorId: string
  pathologyId: string
}

export type GroupBy = 'year' | 'month' | 'day' | 'pathology' | 'doctor' | 'state' | 'insurer'

export interface LoadOut {
  loaded_at: string | null
  studies: number | null
}
