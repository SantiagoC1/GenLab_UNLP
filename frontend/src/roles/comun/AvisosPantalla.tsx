import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { errorMessage } from '../../lib/api'
import {
  getNotifications,
  getPendingNotifications,
  type Notification,
} from '../../lib/notifications'
import { useRol } from '../rol-context'
import { Button } from '../../components/Button'
import { LoadingRows } from '../../components/Skeleton'
import { PageHeader } from '../../components/PageHeader'
import { Alert } from '../../components/Alert'

const PAGE_SIZE = 50

function getStudyDestination(
  role: string | null | undefined,
  studyId: number | null,
): string | null {
  if (studyId === null || !Number.isSafeInteger(studyId) || studyId <= 0) {
    return null
  }

  const params = new URLSearchParams({
    study_id: String(studyId),
  })

  switch (role) {
    case 'paciente':
      return `/paciente/estudios?${params}`

    case 'medico_tratante':
      return `/medico_tratante/estudios?${params}`

    case 'administrativo_laboratorio':
      return `/administrativo_laboratorio/autorizaciones?${params}`

    case 'bioinformatico':
      return `/bioinformatico/estudios-disponibles?${params}`

    default:
      return null
  }
}

interface NotificationsState {
  notifications: Notification[]
  pendingCount: number
  loading: boolean
  error: string
  hasMore: boolean
}

function NotificationsList() {
  const { rol } = useRol()
  const [state, setState] = useState<NotificationsState>({
    notifications: [],
    pendingCount: 0,
    loading: true,
    error: '',
    hasMore: false,
  })

  const [page, setPage] = useState(0)
  const [refreshKey, setRefreshKey] = useState(0)

  useEffect(() => {
    let active = true

    async function loadNotifications() {
      try {
        const [notifications, pending] = await Promise.all([
          getNotifications(PAGE_SIZE, page * PAGE_SIZE),
          getPendingNotifications(),
        ])

        if (!active) return

        setState({
          notifications,
          pendingCount: pending.count,
          loading: false,
          error: '',
          hasMore: notifications.length === PAGE_SIZE,
        })
      } catch (error) {
        if (!active) return

        setState({
          notifications: [],
          pendingCount: 0,
          loading: false,
          error: errorMessage(error),
          hasMore: false,
        })
      }
    }

    void loadNotifications()

    return () => {
      active = false
    }
  }, [page, refreshKey])

  function refresh() {
    setState((previous) => ({
      ...previous,
      loading: true,
      error: '',
    }))

    setRefreshKey((previous) => previous + 1)
  }

  function changePage(nextPage: number) {
    setState((previous) => ({
      ...previous,
      loading: true,
      error: '',
      notifications: [],
    }))

    setPage(nextPage)
  }

  return (
    <div className="rounded-card border border-hair bg-panel shadow-card p-5">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg font-semibold">Avisos</h2>

        <div className="flex flex-wrap items-center gap-3">
          {!state.loading && !state.error && (
            <span className="rounded-full bg-panel-2 px-3 py-1 text-sm">
              {state.pendingCount} pendiente(s)
            </span>
          )}

          <Button onClick={refresh} disabled={state.loading}>
            Actualizar
          </Button>
        </div>
      </div>

      {state.error && <Alert kind="error">{state.error}</Alert>}

      {state.loading && <LoadingRows rows={3} label="Cargando avisos..." />}

      {!state.loading && !state.error && state.notifications.length === 0 && (
        <p className="text-sm text-muted">
          {page === 0 ? 'No tenés avisos.' : 'No hay más avisos.'}
        </p>
      )}

      {!state.loading && !state.error && (
        <div className="space-y-3">
          {state.notifications.map((notification) => (
            <article
              key={notification.id}
              className="rounded-card border border-hair bg-panel shadow-card p-4"
            >
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0 flex-1">
                  <h3 className="font-semibold">
                    {notification.study_id !== null
                      ? `Estudio #${notification.study_id}`
                      : 'Aviso general'}
                  </h3>

                  <p className="mt-1 whitespace-pre-wrap break-words text-sm text-muted">
                    {notification.message}
                  </p>

                  <p className="mt-2 text-xs text-muted">
                    {new Date(notification.created_at).toLocaleString('es-AR')}
                  </p>
                  {getStudyDestination(rol, notification.study_id) !== null && (
                    <Link
                      to={getStudyDestination(rol, notification.study_id)!}
                      className="mt-3 inline-block text-sm font-medium text-brand-strong underline"
                    >
                      Ver estudio
                    </Link>
                  )}
                </div>

                {!notification.is_read && (
                  <span className="rounded-full bg-warn-soft px-3 py-1 text-xs font-semibold text-warn">
                    Pendiente
                  </span>
                )}
              </div>
            </article>
          ))}
        </div>
      )}

      {!state.loading && !state.error && (page > 0 || state.hasMore) && (
        <div className="mt-5 flex flex-wrap items-center justify-between gap-3">
          <Button disabled={page === 0} onClick={() => changePage(page - 1)}>
            Anterior
          </Button>

          <span className="text-sm text-muted">Página {page + 1}</span>

          <Button disabled={!state.hasMore} onClick={() => changePage(page + 1)}>
            Siguiente
          </Button>
        </div>
      )}
    </div>
  )
}

export default function AvisosPantalla() {
  const { rol, session } = useRol()

  const identityKey = JSON.stringify([rol, session?.token ?? null])

  return (
    <section className="space-y-6">
      <PageHeader
        title="Mis avisos"
        description="Consultá las novedades relacionadas con tus estudios."
      />

      <NotificationsList key={identityKey} />
    </section>
  )
}
