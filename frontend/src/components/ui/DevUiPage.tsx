import { useMemo, useState, type ReactNode } from 'react'
import { Button } from '../Button'
import { ThemeToggle } from '../ThemeToggle'
import {
  AUTHORIZATION_STATUS,
  ConfirmDialog,
  DataTable,
  EmptyState,
  FilterBar,
  PageHeader,
  PAYMENT_STATUS,
  Skeleton,
  SkeletonRows,
  SkeletonText,
  StatCard,
  STUDY_STATUS,
  StatusBadge,
  Tabs,
  Timeline,
  ToastProvider,
  WorkQueueSummary,
  useToast,
  type Column,
  type Density,
  type RowId,
} from './index'

/**
 * Every component of the UI kit in all its variants, to review them in both themes. Only exists
 * in development (`/dev/ui`). The data is invented.
 */
interface DemoStudy {
  id: number
  patient: string
  state: keyof typeof STUDY_STATUS
  genes: number
  requested: string
}

const STUDIES: DemoStudy[] = [
  { id: 12, patient: 'Lucía Fernández', state: 'Pagado', genes: 6, requested: '2026-11-10' },
  { id: 11, patient: 'Martín Gómez', state: 'Creado', genes: 5, requested: '2026-11-09' },
  { id: 9, patient: 'Sofía Ramírez', state: 'EnViajeACorea', genes: 8, requested: '2026-10-28' },
  { id: 8, patient: 'Hernán Silva', state: 'Rechazado', genes: 12, requested: '2026-10-21' },
  { id: 7, patient: 'Paula Ramos', state: 'TurnoSacado', genes: 7, requested: '2026-10-19' },
  {
    id: 5,
    patient: 'Diego Torres',
    state: 'ResultadoDisponible',
    genes: 5,
    requested: '2026-09-30',
  },
]

const COLUMNS: Column<DemoStudy>[] = [
  {
    id: 'id',
    header: 'Estudio',
    cell: (s) => `N° ${s.id}`,
    sortValue: (s) => s.id,
    primary: true,
  },
  { id: 'patient', header: 'Paciente', cell: (s) => s.patient, sortValue: (s) => s.patient },
  {
    id: 'state',
    header: 'Estado',
    cell: (s) => <StatusBadge kind="estudio" status={s.state} />,
    sortValue: (s) => STUDY_STATUS[s.state].label,
  },
  {
    id: 'genes',
    header: 'Genes',
    cell: (s) => s.genes,
    sortValue: (s) => s.genes,
    align: 'end',
  },
  {
    id: 'requested',
    header: 'Pedido',
    cell: (s) => new Date(s.requested).toLocaleDateString('es-AR', { timeZone: 'UTC' }),
    sortValue: (s) => new Date(s.requested),
  },
]

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="space-y-3 border-t border-hair pt-6">
      <h2 className="text-subtitle font-semibold text-ink">{title}</h2>
      {children}
    </section>
  )
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="space-y-1.5">
      <p className="text-xs font-medium text-muted">{label}</p>
      <div className="flex flex-wrap items-center gap-2">{children}</div>
    </div>
  )
}

function ToastDemo() {
  const { notify } = useToast()
  return (
    <div className="flex flex-wrap gap-2">
      <Button
        variant="secondary"
        onClick={() => notify('Presupuesto emitido. El paciente recibió un aviso.')}
      >
        Éxito
      </Button>
      <Button
        variant="secondary"
        onClick={() => notify('Hay una obra social que todavía no respondió.', 'info')}
      >
        Información
      </Button>
      <Button
        variant="secondary"
        onClick={() =>
          notify('No se pudo conectar con el módulo de obras sociales. No se cambió nada.', 'error')
        }
      >
        Error
      </Button>
    </div>
  )
}

function Demo() {
  const [query, setQuery] = useState('')
  const [states, setStates] = useState<string[]>([])
  const [density, setDensity] = useState<Density>('comfortable')
  const [active, setActive] = useState<RowId | null>(12)
  const [selected, setSelected] = useState<ReadonlySet<RowId>>(new Set([11]))
  const [confirm, setConfirm] = useState<null | 'default' | 'destructive'>(null)

  const filtered = useMemo(
    () =>
      STUDIES.filter(
        (s) =>
          (!query || `${s.id} ${s.patient}`.toLowerCase().includes(query.toLowerCase())) &&
          (states.length === 0 || states.includes(s.state)),
      ),
    [query, states],
  )

  return (
    <div className="mx-auto max-w-5xl space-y-8 p-4 sm:p-8">
      <PageHeader
        title="Componentes de interfaz"
        description="Todas las variantes de los componentes compartidos, para revisarlas en claro y en oscuro."
        breadcrumbs={[
          { label: 'Inicio', to: '/' },
          { label: 'Desarrollo' },
          { label: 'Componentes' },
        ]}
        secondaryActions={<Button variant="secondary">Actualizar</Button>}
        primaryAction={<Button>Emitir presupuesto</Button>}
      >
        <WorkQueueSummary
          label="Pendientes del laboratorio"
          items={[
            { id: 'a', label: 'Estudios sin presupuesto', count: 3, to: '/dev/ui' },
            { id: 'b', label: 'Autorizaciones por registrar', count: 0 },
            { id: 'c', label: 'Remuestreos pendientes', loading: true },
          ]}
        />
      </PageHeader>
      <div className="flex justify-end">
        <ThemeToggle />
      </div>

      <Section title="StatusBadge">
        <Row label="Estudio (los 12 estados)">
          {(Object.keys(STUDY_STATUS) as Array<keyof typeof STUDY_STATUS>).map((s) => (
            <StatusBadge key={s} kind="estudio" status={s} />
          ))}
        </Row>
        <Row label="Autorización">
          {Object.keys(AUTHORIZATION_STATUS).map((s) => (
            <StatusBadge key={s} kind="autorizacion" status={s} />
          ))}
        </Row>
        <Row label="Pago">
          {Object.keys(PAYMENT_STATUS).map((s) => (
            <StatusBadge key={s} kind="pago" status={s} />
          ))}
          <StatusBadge kind="estudio" status="UnEstadoNuevo" />
        </Row>
      </Section>

      <Section title="StatCard">
        <div className="flex flex-wrap gap-2 rounded-card border border-hair bg-panel py-1">
          <StatCard label="Estudios sin presupuesto" count={3} to="/dev/ui" />
          <StatCard label="Autorizaciones por registrar" count={0} />
          <StatCard label="Remuestreos pendientes" loading />
          <StatCard label="Turnos de hoy" />
        </div>
      </Section>

      <Section title="FilterBar y DataTable">
        <FilterBar
          search={query}
          onSearchChange={setQuery}
          searchLabel="Buscar un estudio"
          placeholder="Buscar por número o paciente"
          filters={[
            {
              id: 'state',
              label: 'Estado',
              multiple: true,
              value: states,
              options: (
                ['Creado', 'Pagado', 'TurnoSacado', 'EnViajeACorea', 'Rechazado'] as const
              ).map((s) => ({
                value: s,
                label: STUDY_STATUS[s].label,
                count: STUDIES.filter((x) => x.state === s).length,
              })),
            },
          ]}
          onFilterChange={(_, values) => setStates(values)}
          onClear={() => {
            setQuery('')
            setStates([])
          }}
          resultCount={filtered.length}
          resultNoun={['estudio', 'estudios']}
        />
        <DataTable
          caption="Estudios de ejemplo"
          columns={COLUMNS}
          rows={filtered}
          getRowId={(s) => s.id}
          defaultSort={{ id: 'id', direction: 'desc' }}
          densityToggle
          density={density}
          onDensityChange={setDensity}
          onRowClick={(s) => setActive(s.id)}
          activeRowId={active}
          selectable
          selectedIds={selected}
          onSelectionChange={setSelected}
          selectionLabel={(s) => `Seleccionar el estudio ${s.id}`}
          empty={
            <EmptyState
              compact
              title="Ningún estudio coincide con la búsqueda"
              description="Probá con otro número o quitá los filtros."
              action={
                <Button
                  variant="secondary"
                  onClick={() => {
                    setQuery('')
                    setStates([])
                  }}
                >
                  Limpiar filtros
                </Button>
              }
            />
          }
        />
        <Row label="Cargando">
          <div className="w-full">
            <DataTable
              caption="Cargando"
              columns={COLUMNS}
              rows={[]}
              getRowId={(s) => s.id}
              loading
              loadingRows={3}
            />
          </div>
        </Row>
        <Row label="Error">
          <div className="w-full">
            <DataTable
              caption="Con error"
              columns={COLUMNS}
              rows={[]}
              getRowId={(s) => s.id}
              error="No se pudo cargar la lista de estudios."
              onRetry={() => {}}
            />
          </div>
        </Row>
        <Row label="Vacía">
          <div className="w-full">
            <DataTable
              caption="Vacía"
              columns={COLUMNS}
              rows={[]}
              getRowId={(s) => s.id}
              empty={
                <EmptyState
                  compact
                  title="No hay estudios sin presupuesto"
                  description="Aparecen cuando un médico da de alta un estudio."
                />
              }
            />
          </div>
        </Row>
        <Row label="En pantallas angostas se ve así (tarjetas)">
          <div className="w-full max-w-sm">
            <DataTable
              caption="Estudios en tarjetas"
              layout="cards"
              columns={COLUMNS}
              rows={STUDIES.slice(0, 3)}
              getRowId={(s) => s.id}
              onRowClick={(s) => setActive(s.id)}
              activeRowId={active}
            />
          </div>
        </Row>
      </Section>

      <Section title="Timeline">
        <div className="grid gap-8 md:grid-cols-2">
          <Timeline
            label="Historial del estudio 12, más reciente primero"
            items={[
              {
                id: 1,
                status: { kind: 'estudio', status: 'Creado' },
                at: '2026-11-10T12:00:00Z',
                actor: 'Dra. Ana Pérez',
              },
              {
                id: 2,
                status: { kind: 'estudio', status: 'Pagado' },
                at: '2026-11-12T15:30:00Z',
                actor: 'Lucía Fernández',
                note: 'Pago con Mercado Pago en 3 cuotas.',
              },
              {
                id: 3,
                status: { kind: 'estudio', status: 'TurnoSacado' },
                at: '2026-11-13T09:10:00Z',
                actor: 'Lucía Fernández',
              },
              {
                id: 4,
                status: { kind: 'estudio', status: 'ListoParaRetirar' },
                at: '2026-11-17T11:00:00Z',
              },
            ]}
          />
          <Timeline
            label="Respuesta de la obra social, desde el principio"
            order="asc"
            items={[
              {
                id: 1,
                status: { kind: 'autorizacion', status: 'Pendiente' },
                at: '2026-11-10T12:00:00Z',
                actor: 'Paciente',
              },
              {
                id: 2,
                status: { kind: 'autorizacion', status: 'Rechazado' },
                at: '2026-11-11T10:00:00Z',
                actor: 'Marta Díaz',
                note: 'No cubre estudios genéticos.',
              },
              {
                id: 3,
                title: 'Demanda presentada',
                tone: 'info',
                at: '2026-11-14T16:45:00Z',
                actor: 'Paciente',
              },
            ]}
          />
        </div>
      </Section>

      <Section title="EmptyState y Skeleton">
        <div className="grid gap-4 md:grid-cols-2">
          <EmptyState
            title="No hay autorizaciones pendientes"
            description="Aparecen cuando un paciente elige una obra social."
            action={<Button variant="secondary">Ver estudios</Button>}
          />
          <EmptyState compact icon="search" title="Sin resultados" />
        </div>
        <div className="grid gap-4 md:grid-cols-3">
          <SkeletonText lines={3} />
          <SkeletonRows rows={2} />
          <div className="flex items-center gap-3">
            <Skeleton className="size-10 rounded-full" />
            <Skeleton className="h-4 w-32" />
          </div>
        </div>
      </Section>

      <Section title="Toast">
        <ToastDemo />
      </Section>

      <Section title="ConfirmDialog">
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" onClick={() => setConfirm('default')}>
            Confirmación
          </Button>
          <Button variant="danger" onClick={() => setConfirm('destructive')}>
            Confirmación destructiva
          </Button>
        </div>
        <ConfirmDialog
          open={confirm !== null}
          title={
            confirm === 'destructive'
              ? '¿Pedir el remuestreo del estudio 9?'
              : '¿Emitir el presupuesto?'
          }
          confirmLabel={confirm === 'destructive' ? 'Pedir el remuestreo' : 'Emitir presupuesto'}
          variant={confirm === 'destructive' ? 'destructive' : 'default'}
          onConfirm={() => setConfirm(null)}
          onCancel={() => setConfirm(null)}
        >
          {confirm === 'destructive'
            ? 'El estudio vuelve a Turno sacado y el paciente tiene que sacar un turno nuevo, sin costo.'
            : 'El paciente recibe un aviso con el importe: USD 590.'}
        </ConfirmDialog>
      </Section>

      <Section title="Tabs">
        <Tabs
          label="Estudio 12"
          items={[
            {
              id: 'detail',
              label: 'Detalle',
              content: (
                <p className="text-sm text-ink-soft">
                  Lucía Fernández, 6 genes, pedido el 10/11/2026.
                </p>
              ),
            },
            {
              id: 'history',
              label: 'Historial',
              count: 4,
              content: <p className="text-sm text-ink-soft">Cuatro cambios de estado.</p>,
            },
            {
              id: 'documents',
              label: 'Documentos',
              content: (
                <p className="text-sm text-ink-soft">Orden de extracción y consentimiento.</p>
              ),
            },
            { id: 'payments', label: 'Pagos', disabled: true, content: null },
          ]}
        />
      </Section>
    </div>
  )
}

export default function DevUiPage() {
  return (
    <ToastProvider>
      <main className="min-h-dvh bg-bg">
        <Demo />
      </main>
    </ToastProvider>
  )
}
