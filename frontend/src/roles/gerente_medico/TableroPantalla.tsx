import { useId, useState, type ReactNode } from 'react'
import type { UseQueryResult } from '@tanstack/react-query'
import { BarChart } from '../../components/charts/BarChart'
import { ColumnChart } from '../../components/charts/ColumnChart'
import { LineChart } from '../../components/charts/LineChart'
import { StackedBarChart } from '../../components/charts/StackedBarChart'
import { EmptyState } from '../../components/EmptyState'
import { ErrorState } from '../../components/ErrorState'
import { PageContainer } from '../../components/PageContainer'
import { PageHeader } from '../../components/PageHeader'
import { LoadingBlock } from '../../components/Skeleton'
import { Table, TD_CLASS, TH_CLASS } from '../../components/Table'
import { TextField } from '../../components/TextField'
import { Button } from '../../components/Button'
import { ApiError } from '../../lib/api'
import {
  DEFAULT_DELAY_DAYS,
  formatArs,
  formatDuration,
  formatInteger,
  formatMonth,
  formatUsd,
  rangeError,
  rangeParams,
  stateLabel,
  toDays,
  useDashboard,
  type BottlenecksData,
  type CashData,
  type DashboardRange,
  type DebtsData,
  type InsurerInvoiced,
  type PaymentDelaysData,
  type TimesData,
} from '../../lib/dashboard'

const MAX_DEBTORS = 8
const AGE_SERIES = [
  { fill: 'fill-ok', swatch: 'bg-ok' },
  { fill: 'fill-info', swatch: 'bg-info' },
  { fill: 'fill-warn', swatch: 'bg-warn' },
  { fill: 'fill-error', swatch: 'bg-error' },
]

/**
 * The management dashboard: times, bottlenecks, cash, payment delays and debts. Every number comes
 * from the API (`/tablero`); the screen never makes one up. Each indicator loads, fails and
 * retries on its own, and says so when there is not enough data to calculate it.
 */
export default function TableroPantalla() {
  const [range, setRange] = useState<DashboardRange>({ since: '', until: '' })
  const [delayDays, setDelayDays] = useState(String(DEFAULT_DELAY_DAYS))
  const invalidRange = rangeError(range)
  const delayValid = /^\d{1,4}$/.test(delayDays) && Number(delayDays) <= 3650
  const params = rangeParams(range)

  return (
    <PageContainer wide>
      <PageHeader
        title="Tablero de gerencia"
        description="Tiempos, cuellos de botella, caja, retrasos de pago y deudas, calculados con los estados de los estudios y el registro financiero. Importes en USD. Tiempo corrido de calendario: cuentan fines de semana y feriados."
      />

      <form
        onSubmit={(event) => event.preventDefault()}
        aria-label="Filtro por fechas"
        className="mb-8 rounded-card border border-hair bg-panel p-4 shadow-card"
      >
        <div className="grid gap-4 sm:grid-cols-[1fr_1fr_auto] sm:items-start">
          <TextField
            label="Desde"
            type="date"
            value={range.since}
            max={range.until || undefined}
            onChange={(event) => setRange({ ...range, since: event.target.value })}
          />
          <TextField
            label="Hasta"
            type="date"
            value={range.until}
            min={range.since || undefined}
            error={invalidRange ?? undefined}
            onChange={(event) => setRange({ ...range, until: event.target.value })}
          />
          <div className="sm:mt-6">
            <Button
              type="button"
              variant="secondary"
              onClick={() => setRange({ since: '', until: '' })}
              disabled={!range.since && !range.until}
            >
              Quitar el filtro
            </Button>
          </div>
        </div>
        <p className="mt-3 text-sm text-muted">
          El filtro se aplica a los tiempos, a la caja y a lo facturado a obras sociales. Los
          estudios detenidos, los retrasos de pago y los saldos son los de hoy.
        </p>
      </form>

      <div className="space-y-12">
        <TimesSection params={params} enabled={!invalidRange} />
        <BottlenecksSection params={params} enabled={!invalidRange} />
        <CashSection params={params} enabled={!invalidRange} />
        <DelaysSection days={delayDays} onDays={setDelayDays} valid={delayValid} />
        <DebtsSection params={params} enabled={!invalidRange} />
      </div>
    </PageContainer>
  )
}

// --- shared pieces ---------------------------------------------------------------------------

function Section({
  title,
  intro,
  children,
}: {
  title: string
  intro: string
  children: ReactNode
}) {
  const headingId = useId()
  return (
    <section aria-labelledby={headingId}>
      <h2 id={headingId} className="text-subtitle font-semibold text-ink">
        {title}
      </h2>
      <p className="mt-1 mb-4 text-sm text-muted">{intro}</p>
      <div className="space-y-4">{children}</div>
    </section>
  )
}

interface IndicatorProps<T> {
  query: UseQueryResult<T>
  /** What to tell when the data came but there is nothing to calculate with. */
  empty: (data: T) => string | null
  notes: (data: T) => string[]
  loadingLabel: string
  children: (data: T) => ReactNode
}

/** Loading, error with retry, empty with the reason, or the indicator and its notes. */
function Indicator<T>({ query, empty, notes, loadingLabel, children }: IndicatorProps<T>) {
  if (query.isPending && query.fetchStatus === 'idle') {
    return <EmptyState>Corregí el rango de fechas para ver este indicador.</EmptyState>
  }
  if (query.isPending) return <LoadingBlock label={loadingLabel} />
  if (query.isError) {
    return (
      <ErrorState onRetry={() => void query.refetch()} retrying={query.isFetching}>
        {query.error instanceof ApiError
          ? query.error.message
          : 'No pudimos cargar este indicador. Revisá tu conexión.'}
      </ErrorState>
    )
  }
  const reason = empty(query.data)
  if (reason) {
    return (
      <>
        <EmptyState>{reason}</EmptyState>
        <Notes notes={notes(query.data)} />
      </>
    )
  }
  return (
    <>
      {children(query.data)}
      <Notes notes={notes(query.data)} />
    </>
  )
}

function Notes({ notes }: { notes: string[] }) {
  if (notes.length === 0) return null
  return (
    <ul className="space-y-1 text-xs text-muted">
      {notes.map((note) => (
        <li key={note}>{note}</li>
      ))}
    </ul>
  )
}

function Kpi({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="rounded-card border border-hair bg-panel p-4">
      <dt className="text-sm text-ink-soft">{label}</dt>
      <dd className="mt-1 text-2xl font-semibold text-ink tabular-nums">{value}</dd>
      {hint && <dd className="mt-1 text-xs text-muted">{hint}</dd>}
    </div>
  )
}

function plural(count: number, one: string, many: string): string {
  return `${formatInteger(count)} ${count === 1 ? one : many}`
}

// --- times -----------------------------------------------------------------------------------

function TimesSection({ params, enabled }: { params: Record<string, string>; enabled: boolean }) {
  const query = useDashboard<TimesData>('tiempos', params, enabled)
  return (
    <Section
      title="Tiempos"
      intro="Cuánto tardan los estudios en cada etapa y desde la solicitud hasta el resultado."
    >
      <Indicator
        query={query}
        loadingLabel="Cargando los tiempos…"
        empty={(d) =>
          d.by_state.length === 0 && d.request_to_result.studies === 0
            ? 'Todavía no hay estudios con cambios de estado terminados en este período, así que no se pueden calcular tiempos.'
            : null
        }
        notes={(d) => d.notes}
      >
        {(d) => <TimesBody data={d} />}
      </Indicator>
    </Section>
  )
}

function TimesBody({ data }: { data: TimesData }) {
  const total = data.request_to_result
  const slowest = [...data.by_state].sort((a, b) => b.mean_seconds - a.mean_seconds)
  return (
    <>
      <dl className="grid gap-3 sm:grid-cols-2">
        <Kpi
          label="Tiempo medio de la solicitud al resultado"
          value={total.mean_seconds === null ? 'Sin datos' : formatDuration(total.mean_seconds)}
          hint={
            total.studies === 0
              ? 'Ningún estudio llegó al resultado en el período.'
              : `Sobre ${plural(total.studies, 'estudio', 'estudios')} con resultado.`
          }
        />
        <Kpi
          label="Etapa más lenta"
          value={slowest.length > 0 ? stateLabel(slowest[0].state) : 'Sin datos'}
          hint={
            slowest.length > 0 ? `${formatDuration(slowest[0].mean_seconds)} de media.` : undefined
          }
        />
      </dl>
      {data.request_to_result_monthly.length > 0 && (
        <LineChart
          title="¿El tiempo hasta el resultado mejora o empeora? Tiempo medio de la solicitud al resultado, por mes (días)"
          summary={`Tiempo medio de la solicitud al resultado en días, mes por mes: ${data.request_to_result_monthly
            .map((m) => `${formatMonth(m.month)} ${formatDuration(m.mean_seconds)}`)
            .join(', ')}.`}
          valueHeader="Días (media)"
          points={data.request_to_result_monthly.map((m) => ({
            label: formatMonth(m.month),
            value: toDays(m.mean_seconds),
            display: formatDuration(m.mean_seconds),
          }))}
        />
      )}
      {slowest.length > 0 && (
        <BarChart
          title="¿En qué etapa conviene intervenir primero? Tiempo medio en cada estado (días)"
          summary={`Tiempo medio en cada estado, de mayor a menor: ${slowest
            .map((s) => `${stateLabel(s.state)} ${formatDuration(s.mean_seconds)}`)
            .join(', ')}.`}
          valueHeader="Tiempo medio"
          items={slowest.map((s) => ({
            label: stateLabel(s.state),
            value: s.mean_seconds,
            display: `${formatDuration(s.mean_seconds)} · ${plural(s.stays, 'permanencia', 'permanencias')}`,
          }))}
        />
      )}
    </>
  )
}

// --- bottlenecks -----------------------------------------------------------------------------

function BottlenecksSection({
  params,
  enabled,
}: {
  params: Record<string, string>
  enabled: boolean
}) {
  const query = useDashboard<BottlenecksData>('cuellos-de-botella', params, enabled)
  return (
    <Section
      title="Cuellos de botella"
      intro="Dónde están hoy los estudios que todavía no terminaron y hace cuánto esperan."
    >
      <Indicator
        query={query}
        loadingLabel="Cargando los cuellos de botella…"
        empty={(d) =>
          d.stuck_now.length === 0 && d.without_date === 0
            ? 'No hay estudios en curso: todos tienen su resultado o todavía no se cargó ninguno.'
            : null
        }
        notes={(d) => d.notes}
      >
        {(d) => {
          const labels = d.stuck_now[0]?.buckets.map((b) => b.label) ?? []
          const series = labels.map((name, index) => ({ name, ...AGE_SERIES[index] }))
          const waiting = d.stuck_now.reduce((sum, s) => sum + s.total, 0)
          return (
            <>
              {d.stuck_now.length > 0 && (
                <StackedBarChart
                  title="¿Qué estudios necesitan atención hoy? Estudios detenidos por estado y antigüedad"
                  summary={`Estudios en curso por estado, según cuánto llevan en él: ${d.stuck_now
                    .map(
                      (s) =>
                        `${stateLabel(s.state)} ${plural(s.total, 'estudio', 'estudios')}, el más antiguo ${plural(s.oldest_days, 'día', 'días')}`,
                    )
                    .join('; ')}.`}
                  series={series}
                  rows={d.stuck_now.map((s) => ({
                    label: stateLabel(s.state),
                    values: s.buckets.map((b) => b.count),
                  }))}
                  formatTotal={(total) => plural(total, 'estudio', 'estudios')}
                />
              )}
              <p className="text-sm text-ink-soft">
                {plural(waiting, 'estudio en curso', 'estudios en curso')} en total.
                {d.without_date > 0 &&
                  ` ${plural(d.without_date, 'estudio', 'estudios')} sin fecha del último cambio: no se pueden ubicar por antigüedad.`}
              </p>
            </>
          )
        }}
      </Indicator>
    </Section>
  )
}

// --- cash ------------------------------------------------------------------------------------

function CashSection({ params, enabled }: { params: Record<string, string>; enabled: boolean }) {
  const query = useDashboard<CashData>('caja', params, enabled)
  return (
    <Section
      title="Caja"
      intro="Lo que ingresó por pagos particulares y de Mercado Pago, aparte de lo facturado a las obras sociales."
    >
      <Indicator
        query={query}
        loadingLabel="Cargando la caja…"
        empty={(d) =>
          d.monthly.length === 0 && d.invoiced_to_insurers.length === 0
            ? 'No hay pagos registrados en este período.'
            : null
        }
        notes={(d) => d.notes}
      >
        {(d) => <CashBody data={d} />}
      </Indicator>
    </Section>
  )
}

function CashBody({ data }: { data: CashData }) {
  const reference = data.reference_ars
  return (
    <>
      <dl className="grid gap-3 sm:grid-cols-2">
        <Kpi label="Cobrado en el período" value={formatUsd(data.collected_usd)} />
        <Kpi label="Descuento de cupones" value={formatUsd(data.discount_usd)} />
      </dl>
      {reference && (
        <p className="text-sm text-ink-soft">
          Referencia: {formatArs(reference.amount_ars)} (1 USD = {formatInteger(reference.usd_rate)}{' '}
          ARS). {reference.label}
        </p>
      )}
      {data.monthly.length > 0 ? (
        <ColumnChart
          title="¿Cuánto se cobró y cuánto se resignó en descuentos? Cobrado y descuento de cupones, por mes (USD)"
          summary={`Cobrado y descuento de cupones por mes, en USD: ${data.monthly
            .map(
              (m) =>
                `${formatMonth(m.month)} cobrado ${formatUsd(m.collected_usd)}, descuento ${formatUsd(m.discount_usd)}`,
            )
            .join('; ')}.`}
          series={[
            { name: 'Cobrado', fill: 'fill-brand', swatch: 'bg-brand' },
            { name: 'Descuento de cupones', fill: 'fill-cyan', swatch: 'bg-cyan' },
          ]}
          columns={data.monthly.map((m) => ({
            label: formatMonth(m.month),
            values: [m.collected_usd, m.discount_usd],
          }))}
          format={formatInteger}
        />
      ) : (
        <EmptyState>No hubo cobros particulares ni de Mercado Pago en este período.</EmptyState>
      )}
      <InsurersChart
        title="¿A qué obras sociales hay que reclamarles? Facturado a cada obra social (USD)"
        items={data.invoiced_to_insurers}
      />
    </>
  )
}

function InsurersChart({ title, items }: { title: string; items: InsurerInvoiced[] }) {
  if (items.length === 0) {
    return <EmptyState>Ninguna obra social autorizó estudios en este período.</EmptyState>
  }
  return (
    <>
      <p
        role="note"
        className="rounded-control border border-warning-line bg-warning-soft p-3 text-sm text-warning"
      >
        Es lo facturado, no lo cobrado: no se sabe si la obra social pagó.
      </p>
      <BarChart
        title={title}
        summary={`Facturado a cada obra social en USD, de mayor a menor: ${items
          .map((i) => `${i.insurer} ${formatUsd(i.invoiced_usd)}`)
          .join(', ')}. No se sabe si la obra social pagó.`}
        valueHeader="Facturado (USD)"
        items={items.map((i) => ({
          label: i.insurer,
          value: i.invoiced_usd,
          display: `${formatUsd(i.invoiced_usd)} · ${plural(i.studies, 'estudio', 'estudios')}`,
        }))}
      />
    </>
  )
}

// --- payment delays --------------------------------------------------------------------------

function DelaysSection({
  days,
  onDays,
  valid,
}: {
  days: string
  onDays: (value: string) => void
  valid: boolean
}) {
  const query = useDashboard<PaymentDelaysData>('retrasos-de-pago', { dias: days }, valid)
  return (
    <Section
      title="Retrasos de pago"
      intro="Pacientes con el presupuesto emitido que todavía no pagaron."
    >
      <div className="max-w-xs">
        <TextField
          label="Días sin pagar (mínimo)"
          type="number"
          inputMode="numeric"
          min={0}
          max={3650}
          value={days}
          error={valid ? undefined : 'Ingresá un número de días entre 0 y 3650.'}
          onChange={(event) => onDays(event.target.value)}
        />
      </div>
      <Indicator
        query={query}
        loadingLabel="Cargando los retrasos de pago…"
        empty={(d) =>
          d.overdue.length === 0 && d.pending_authorizations.length === 0
            ? `Ningún estudio lleva ${d.threshold_days} días o más sin pagar.`
            : null
        }
        notes={(d) => d.notes}
      >
        {(d) => (
          <>
            <dl className="grid gap-3 sm:grid-cols-2">
              <Kpi
                label={`Sin pagar hace ${d.threshold_days} días o más`}
                value={plural(d.overdue.length, 'estudio', 'estudios')}
              />
              <Kpi label="Saldo de esos estudios" value={formatUsd(d.overdue_balance_usd)} />
            </dl>
            <h3 className="text-sm font-semibold text-ink">
              ¿A quién hay que reclamarle el pago? Estudios sin pagar, del más antiguo al más nuevo
            </h3>
            {d.overdue.length === 0 ? (
              <EmptyState>Ningún estudio lleva ese tiempo sin pagar.</EmptyState>
            ) : (
              <Table caption="Estudios con presupuesto sin pagar">
                <thead>
                  <tr>
                    <th scope="col" className={TH_CLASS}>
                      Estudio
                    </th>
                    <th scope="col" className={TH_CLASS}>
                      Paciente
                    </th>
                    <th scope="col" className={TH_CLASS}>
                      Saldo
                    </th>
                    <th scope="col" className={TH_CLASS}>
                      Días sin pagar
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {d.overdue.map((row) => (
                    <tr key={row.study_id}>
                      <th scope="row" className={`${TD_CLASS} font-medium`}>
                        #{row.study_id}
                      </th>
                      <td className={TD_CLASS}>{row.patient}</td>
                      <td className={TD_CLASS}>{formatUsd(row.balance_usd)}</td>
                      <td className={TD_CLASS}>{formatInteger(row.days_waiting)}</td>
                    </tr>
                  ))}
                </tbody>
              </Table>
            )}
            {d.pending_authorizations.length > 0 && (
              <>
                <h3 className="text-sm font-semibold text-ink">
                  ¿Qué obras sociales demoran la respuesta? Autorizaciones pendientes
                </h3>
                <Table caption="Autorizaciones de obra social pendientes">
                  <thead>
                    <tr>
                      <th scope="col" className={TH_CLASS}>
                        Estudio
                      </th>
                      <th scope="col" className={TH_CLASS}>
                        Paciente
                      </th>
                      <th scope="col" className={TH_CLASS}>
                        Obra social
                      </th>
                      <th scope="col" className={TH_CLASS}>
                        Días esperando
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {d.pending_authorizations.map((row) => (
                      <tr key={row.study_id}>
                        <th scope="row" className={`${TD_CLASS} font-medium`}>
                          #{row.study_id}
                        </th>
                        <td className={TD_CLASS}>{row.patient}</td>
                        <td className={TD_CLASS}>{row.insurer}</td>
                        <td className={TD_CLASS}>
                          {row.days_waiting === null
                            ? 'Sin fecha'
                            : formatInteger(row.days_waiting)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </Table>
              </>
            )}
          </>
        )}
      </Indicator>
    </Section>
  )
}

// --- debts -----------------------------------------------------------------------------------

function DebtsSection({ params, enabled }: { params: Record<string, string>; enabled: boolean }) {
  const query = useDashboard<DebtsData>('deudas', params, enabled)
  return (
    <Section
      title="Deudas"
      intro="Saldo a cobrar por paciente. Lo facturado a obras sociales está en la caja."
    >
      <Indicator
        query={query}
        loadingLabel="Cargando las deudas…"
        empty={(d) =>
          d.by_patient.length === 0 ? 'Ningún paciente tiene saldo pendiente hoy.' : null
        }
        notes={(d) => d.notes}
      >
        {(d) => {
          const top = d.by_patient.slice(0, MAX_DEBTORS)
          return (
            <>
              <dl className="grid gap-3 sm:grid-cols-2">
                <Kpi label="Saldo total a cobrar" value={formatUsd(d.total_balance_usd)} />
                <Kpi label="Pacientes con saldo" value={formatInteger(d.by_patient.length)} />
              </dl>
              <BarChart
                title="¿Quiénes concentran el saldo a cobrar? Saldo pendiente por paciente (USD)"
                summary={`Saldo pendiente por paciente en USD, de mayor a menor: ${top
                  .map((p) => `${p.patient} ${formatUsd(p.balance_usd)}`)
                  .join(', ')}.`}
                valueHeader="Saldo (USD)"
                items={top.map((p) => ({
                  label: p.patient,
                  value: p.balance_usd,
                  display: `${formatUsd(p.balance_usd)} · ${plural(p.studies, 'estudio', 'estudios')}`,
                }))}
              />
              {d.by_patient.length > MAX_DEBTORS && (
                <p className="text-sm text-muted">
                  Se muestran los {MAX_DEBTORS} con mayor saldo, de {d.by_patient.length}.
                </p>
              )}
            </>
          )
        }}
      </Indicator>
    </Section>
  )
}
