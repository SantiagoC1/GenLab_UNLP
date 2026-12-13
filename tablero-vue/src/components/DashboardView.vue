<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { api, errorMessage } from '../lib/api'
import { BAR_METRICS, byValue, type BarMetric } from '../lib/bars'
import { formatDateTime } from '../lib/format'
import { filtersQuery } from '../lib/query'
import { levelOf, rangeFor, type Drill } from '../lib/range'
import { clearSession, session } from '../lib/session'
import { stateLabel } from '../lib/states'
import type { DetailOut, Filters, FiltersOut, GroupedOut, LoadOut, Metrics } from '../lib/types'
import BrandLogo from './BrandLogo.vue'
import DetailTable from './DetailTable.vue'
import FiltersBar from './FiltersBar.vue'
import GroupBars from './GroupBars.vue'
import KpiCards from './KpiCards.vue'
import PathologyPie from './PathologyPie.vue'
import ThemeToggle from './ThemeToggle.vue'
import TimeChart, { type TimeMetric } from './TimeChart.vue'

const PAGE_SIZE = 10
const LEVEL_NAMES = { year: 'año', month: 'mes', day: 'día' }
const METRIC_LABELS: Record<TimeMetric, string> = {
  studies: 'Estudios',
  collected_usd: 'Cobrado (USD)',
  budget_usd: 'Presupuestado (USD)',
}
const DOCTOR_METRICS: BarMetric[] = ['studies', 'avg_days_to_result']
const INSURER_METRICS: BarMetric[] = ['studies', 'budget_usd', 'rejection_rate']

const filters = ref<Filters>({ since: '', until: '', doctorId: '', pathologyId: '' })
const options = ref<FiltersOut>({ doctors: [], pathologies: [] })
const metrics = ref<Metrics | null>(null)
const timeline = ref<GroupedOut | null>(null)
const byPathology = ref<GroupedOut | null>(null)
const byDoctor = ref<GroupedOut | null>(null)
const byState = ref<GroupedOut | null>(null)
const byInsurer = ref<GroupedOut | null>(null)
const detail = ref<DetailOut | null>(null)
const lastLoad = ref<LoadOut | null>(null)
const drill = ref<Drill>({ year: null, month: null })
const metric = ref<TimeMetric>('studies')
const doctorMetric = ref<BarMetric>('studies')
const insurerMetric = ref<BarMetric>('studies')

/** Los estados con el nombre legible, en el orden del circuito. */
const statesShown = computed(
  () => byState.value?.groups.map((group) => ({ ...group, label: stateLabel(group.label) })) ?? [],
)
const doctorsShown = computed(() =>
  byDoctor.value ? byValue(byDoctor.value.groups, doctorMetric.value) : [],
)
const insurersShown = computed(() =>
  byInsurer.value ? byValue(byInsurer.value.groups, insurerMetric.value) : [],
)
const page = ref(1)
const error = ref('')
const loading = ref(false)
let lastRequest = 0

/**
 * Pide al backend todo lo que muestra la pantalla con los filtros y el nivel de drill down
 * actuales. Si mientras tanto se pidió otra cosa, la respuesta vieja se descarta para no pisar
 * a la nueva.
 */
async function load(): Promise<void> {
  const request = ++lastRequest
  loading.value = true
  error.value = ''
  try {
    const level = levelOf(drill.value)
    const range = rangeFor(drill.value, filters.value)
    const timeFilters = { ...filters.value, since: range.since, until: range.until }
    const [summary, time, pathologies, doctors, states, insurers, list] = await Promise.all([
      api<Metrics>(`/tablero-bi/resumen${filtersQuery(filters.value)}`),
      api<GroupedOut>(`/tablero-bi/metricas${filtersQuery(timeFilters, { agrupar_por: level })}`),
      api<GroupedOut>(
        `/tablero-bi/metricas${filtersQuery(filters.value, { agrupar_por: 'pathology' })}`,
      ),
      api<GroupedOut>(
        `/tablero-bi/metricas${filtersQuery(filters.value, { agrupar_por: 'doctor' })}`,
      ),
      api<GroupedOut>(
        `/tablero-bi/metricas${filtersQuery(filters.value, { agrupar_por: 'state' })}`,
      ),
      api<GroupedOut>(
        `/tablero-bi/metricas${filtersQuery(filters.value, { agrupar_por: 'insurer' })}`,
      ),
      api<DetailOut>(
        `/tablero-bi/estudios${filtersQuery(filters.value, {
          limite: String(PAGE_SIZE),
          desde_fila: String((page.value - 1) * PAGE_SIZE),
        })}`,
      ),
    ])
    if (request !== lastRequest) return
    metrics.value = summary
    timeline.value = time
    byPathology.value = pathologies
    byDoctor.value = doctors
    byState.value = states
    byInsurer.value = insurers
    detail.value = list
  } catch (e) {
    if (request === lastRequest) error.value = errorMessage(e)
  } finally {
    if (request === lastRequest) loading.value = false
  }
}

/** Carga las opciones de los filtros (médicos y patologías) una sola vez. */
async function loadOptions(): Promise<void> {
  try {
    options.value = await api<FiltersOut>('/tablero-bi/filtros')
  } catch (e) {
    error.value = errorMessage(e)
  }
}

/** Carga cuándo se cargó el warehouse por última vez, que no depende de los filtros. */
async function loadLastLoad(): Promise<void> {
  try {
    lastLoad.value = await api<LoadOut>('/tablero-bi/ultima-carga')
  } catch (e) {
    error.value = errorMessage(e)
  }
}

/** Baja un nivel en la jerarquía de fechas: del año al mes y del mes al día. */
function drillDown(key: string): void {
  if (!drill.value.year) drill.value = { year: key, month: null }
  else if (!drill.value.month) drill.value = { year: drill.value.year, month: key }
  page.value = 1
}

/** Sube a un nivel de la jerarquía de fechas: a todos los años, o al año ya elegido. */
function rollUp(level: 'year' | 'month'): void {
  drill.value = level === 'year' ? { year: null, month: null } : { ...drill.value, month: null }
}

watch(
  filters,
  () => {
    drill.value = { year: null, month: null }
    page.value = 1
  },
  { deep: true },
)
watch([filters, drill, page], () => void load(), { deep: true })

onMounted(() => {
  void loadOptions()
  void loadLastLoad()
  void load()
})
</script>

<template>
  <header class="top">
    <div class="brand">
      <BrandLogo class="logo" />
      <h1>Tablero de gerencia</h1>
    </div>
    <div class="who">
      <span class="muted">{{ session?.email }}</span>
      <ThemeToggle />
      <button @click="clearSession">Salir</button>
    </div>
  </header>

  <main class="page">
    <FiltersBar v-model="filters" :options="options" />

    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-if="loading" class="muted" role="status">Cargando…</p>

    <p v-if="lastLoad" class="muted load">
      <template v-if="lastLoad.loaded_at">
        Datos cargados el {{ formatDateTime(lastLoad.loaded_at) }} ({{
          lastLoad.studies
        }}
        estudios). Se actualizan al correr <code>select dw.refresh();</code> en la base.
      </template>
      <template v-else>
        El warehouse todavía no se cargó: corré <code>select dw.refresh();</code> en la base.
      </template>
    </p>

    <template v-if="metrics">
      <KpiCards :metrics="metrics" />

      <section class="panel" aria-labelledby="time-title">
        <div class="head">
          <h2 id="time-title">Evolución por {{ LEVEL_NAMES[levelOf(drill)] }}</h2>
          <label class="field inline">
            Medir
            <select v-model="metric">
              <option v-for="(label, key) in METRIC_LABELS" :key="key" :value="key">
                {{ label }}
              </option>
            </select>
          </label>
        </div>
        <nav class="crumbs" aria-label="Nivel de fechas">
          <button :disabled="!drill.year" @click="rollUp('year')">Todos los años</button>
          <button v-if="drill.year" :disabled="!drill.month" @click="rollUp('month')">
            {{ drill.year }}
          </button>
          <span v-if="drill.month" aria-current="true">{{ drill.month }}</span>
          <span v-if="levelOf(drill) !== 'day'" class="muted">
            Hacé clic en una columna para ver el detalle.
          </span>
        </nav>
        <TimeChart
          v-if="timeline"
          :groups="timeline.groups"
          :metric="metric"
          :label="METRIC_LABELS[metric]"
          @drill="drillDown"
        />
      </section>

      <div class="two">
        <section class="panel" aria-labelledby="pathology-title">
          <h2 id="pathology-title">Estudios por patología</h2>
          <p class="muted">
            Un estudio con dos patologías cuenta en las dos: la suma puede superar el total.
          </p>
          <PathologyPie v-if="byPathology" :groups="byPathology.groups" />
        </section>
        <section class="panel" aria-labelledby="state-title">
          <h2 id="state-title">Estudios por estado</h2>
          <p class="muted">El estado en que está hoy cada estudio, en el orden del circuito.</p>
          <GroupBars
            v-if="byState"
            :groups="statesShown"
            metric="studies"
            title="estudios por estado"
          />
        </section>
      </div>

      <div class="two">
        <section class="panel" aria-labelledby="doctor-title">
          <div class="head">
            <h2 id="doctor-title">Por médico</h2>
            <label class="field inline">
              Medir
              <select v-model="doctorMetric">
                <option v-for="key in DOCTOR_METRICS" :key="key" :value="key">
                  {{ BAR_METRICS[key].label }}
                </option>
              </select>
            </label>
          </div>
          <GroupBars
            v-if="byDoctor"
            :groups="doctorsShown"
            :metric="doctorMetric"
            :title="`${BAR_METRICS[doctorMetric].label} por médico`"
          />
        </section>
        <section class="panel" aria-labelledby="insurer-title">
          <div class="head">
            <h2 id="insurer-title">Por obra social</h2>
            <label class="field inline">
              Medir
              <select v-model="insurerMetric">
                <option v-for="key in INSURER_METRICS" :key="key" :value="key">
                  {{ BAR_METRICS[key].label }}
                </option>
              </select>
            </label>
          </div>
          <p class="muted">
            «Particular» son los estudios sin obra social. El cobrado no se muestra por obra social:
            lo que se factura a una obra social no cuenta como cobrado.
          </p>
          <GroupBars
            v-if="byInsurer"
            :groups="insurersShown"
            :metric="insurerMetric"
            :title="`${BAR_METRICS[insurerMetric].label} por obra social`"
          />
        </section>
      </div>

      <section class="panel" aria-labelledby="detail-title">
        <h2 id="detail-title">Detalle de estudios</h2>
        <DetailTable
          v-if="detail"
          :detail="detail"
          :page="page"
          :page-size="PAGE_SIZE"
          @page="page = $event"
        />
      </section>

      <p class="muted note">
        Todas las métricas se cuentan en el mes en que se pidió el estudio, incluido lo cobrado.
      </p>
    </template>
  </main>
</template>

<style scoped>
.top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 0.8rem 1.2rem;
  background: var(--panel);
  border-bottom: 1px solid var(--hair);
}
.brand {
  display: flex;
  align-items: center;
  gap: 1rem;
}
.logo {
  height: 3rem;
  width: auto;
}
.brand h1 {
  font-size: 1.125rem;
  color: var(--ink-soft);
}
.who {
  display: flex;
  gap: 0.8rem;
  align-items: center;
}
.page {
  max-width: 76rem;
  margin: 0 auto;
  padding: 1rem;
  display: flex;
  flex-direction: column;
  gap: 1rem;
}
.head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 1rem;
}
.inline {
  flex-direction: row;
  align-items: center;
  gap: 0.5rem;
}
.crumbs {
  display: flex;
  gap: 0.6rem;
  align-items: center;
  margin: 0.6rem 0;
  flex-wrap: wrap;
}
.two {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(20rem, 1fr));
  gap: 1rem;
}
.note,
.load {
  font-size: 0.85rem;
}
</style>
