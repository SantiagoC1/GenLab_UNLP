import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef, useState, type FormEvent } from 'react'
import { Alert } from '../../components/Alert'
import { Button } from '../../components/Button'
import { Card } from '../../components/Card'
import { EmptyState } from '../../components/EmptyState'
import { PageContainer } from '../../components/PageContainer'
import { PageHeader } from '../../components/PageHeader'
import { DataTable, StatusBadge, type Column } from '../../components/ui'
import { PersonFields } from '../../components/PersonFields'
import {
  approveUser,
  createUser,
  getCatalogs,
  listUsers,
  rejectUser,
  unblockUser,
  type User,
} from '../../lib/access'
import {
  EMPTY_PERSON,
  toPayload,
  validatePerson,
  type Errors,
  type PersonData,
} from '../../lib/validation'
import { ETIQUETA_ROL, type Rol } from '../roles'

type UserRow = User

/** The state of an account for the badge: blocked wins, then waiting for approval, then active. */
function userStatus(u: UserRow): 'Activo' | 'Bloqueado' | 'Pendiente' {
  return u.blocked ? 'Bloqueado' : u.approved ? 'Activo' : 'Pendiente'
}

/** Roles que puede dar de alta el administrador: todos menos el paciente, que lo da de alta el médico. */
const CREATABLE_ROLES: readonly Rol[] = [
  'medico_tratante',
  'administrativo_laboratorio',
  'bioinformatico',
  'transportista',
  'gerente_medico',
]

/** Scenario 2 · M1-RF4 to RF6. */
export default function AltaUsuarioPantalla() {
  const queryClient = useQueryClient()
  const [formOpen, setFormOpen] = useState(false)
  const [person, setPerson] = useState<PersonData>(EMPTY_PERSON)
  const [errors, setErrors] = useState<Errors>({})
  const [notice, setNotice] = useState('')
  const form = useRef<HTMLFormElement>(null)

  const users = useQuery({ queryKey: ['users'], queryFn: listUsers })
  const catalogs = useQuery({ queryKey: ['catalogs'], queryFn: getCatalogs })
  const create = useMutation({
    mutationFn: () => createUser(toPayload(person)),
    onSuccess: (user) => {
      queryClient.invalidateQueries({ queryKey: ['users'] })
      setNotice(`Alta guardada. Enviamos las credenciales de acceso a ${user.email}.`)
      setPerson(EMPTY_PERSON)
      setFormOpen(false)
    },
  })

  const unblock = useMutation({
    mutationFn: (id: string) => unblockUser(id),
    onSuccess: (user) => {
      queryClient.invalidateQueries({ queryKey: ['users'] })
      setNotice(`Desbloqueamos la cuenta de ${user.email}.`)
    },
  })

  const approve = useMutation({
    mutationFn: (id: string) => approveUser(id),
    onSuccess: (user) => {
      queryClient.invalidateQueries({ queryKey: ['users'] })
      setNotice(`Aprobamos la cuenta de ${user.email}.`)
    },
  })

  const reject = useMutation({
    mutationFn: (id: string) => rejectUser(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['users'] })
      setNotice('Rechazamos la cuenta y la borramos.')
    },
  })

  const change = <K extends keyof PersonData>(field: K, value: PersonData[K]) =>
    setPerson((current) => ({ ...current, [field]: value }))

  const submit = (event: FormEvent) => {
    event.preventDefault()
    setNotice('')
    const found = validatePerson(person)
    setErrors(found)
    if (Object.keys(found).length === 0) create.mutate()
    // Move focus to the first field with an error so keyboard and screen reader users land on it.
    else
      setTimeout(() => form.current?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus())
  }

  const columns: Column<UserRow>[] = [
    {
      id: 'nombre',
      header: 'Nombre',
      primary: true,
      cell: (u) => `${u.last_name}, ${u.first_name}`,
      sortValue: (u) => `${u.last_name}, ${u.first_name}`,
    },
    { id: 'mail', header: 'Mail', cell: (u) => u.email, sortValue: (u) => u.email },
    {
      id: 'rol',
      header: 'Rol',
      cell: (u) => ETIQUETA_ROL[u.role],
      sortValue: (u) => ETIQUETA_ROL[u.role],
    },
    { id: 'provincia', header: 'Provincia', cell: (u) => u.province ?? '—' },
    {
      id: 'estado',
      header: 'Estado',
      cell: (u) => <StatusBadge kind="usuario" status={userStatus(u)} />,
    },
    {
      id: 'acciones',
      header: 'Acciones',
      cell: (u) => (
        <div className="flex flex-wrap gap-2">
          {!u.approved && (
            <>
              <Button
                loading={approve.isPending && approve.variables === u.id}
                onClick={() => {
                  setNotice('')
                  approve.mutate(u.id)
                }}
              >
                Aprobar
              </Button>
              <Button
                variant="secondary"
                loading={reject.isPending && reject.variables === u.id}
                onClick={() => {
                  setNotice('')
                  reject.mutate(u.id)
                }}
              >
                Rechazar
              </Button>
            </>
          )}
          {u.blocked && (
            <Button
              variant="secondary"
              loading={unblock.isPending && unblock.variables === u.id}
              onClick={() => {
                setNotice('')
                unblock.mutate(u.id)
              }}
            >
              Desbloquear
            </Button>
          )}
        </div>
      ),
    },
  ]

  return (
    <PageContainer wide>
      <PageHeader title="Dar de alta a un usuario" />

      <div className="space-y-4">
        {notice && <Alert kind="success">{notice}</Alert>}
        {unblock.error && <Alert kind="error">{unblock.error.message}</Alert>}
        {approve.error && <Alert kind="error">{approve.error.message}</Alert>}
        {reject.error && <Alert kind="error">{reject.error.message}</Alert>}

        {formOpen ? (
          <Card className="max-w-xl">
            <form ref={form} onSubmit={submit} noValidate className="space-y-4">
              {create.error && <Alert kind="error">{create.error.message}</Alert>}
              <PersonFields
                values={person}
                errors={errors}
                roles={CREATABLE_ROLES}
                catalogs={catalogs.data}
                onChange={change}
              />
              <div className="flex flex-col-reverse gap-2 sm:flex-row">
                <Button
                  variant="secondary"
                  className="w-full sm:w-auto"
                  onClick={() => {
                    create.reset()
                    setFormOpen(false)
                  }}
                >
                  Cancelar
                </Button>
                <Button type="submit" loading={create.isPending} className="w-full sm:w-auto">
                  Guardar el alta
                </Button>
              </div>
            </form>
          </Card>
        ) : (
          <Button
            className="w-full sm:w-auto"
            onClick={() => {
              setNotice('')
              setFormOpen(true)
            }}
          >
            Nuevo usuario
          </Button>
        )}

        <h2 className="pt-2 text-subtitle font-semibold text-ink">Usuarios</h2>
        <DataTable
          caption="Usuarios"
          columns={columns}
          rows={users.data ?? []}
          getRowId={(u) => u.id}
          defaultDensity="compact"
          maxHeightClass="max-h-[70vh]"
          loading={users.isPending}
          error={users.isError ? users.error.message : null}
          onRetry={() => void users.refetch()}
          empty={
            <EmptyState>
              <p>Todavía no hay usuarios.</p>
              <p className="mt-1">Creá el primero con «Nuevo usuario».</p>
            </EmptyState>
          }
        />
      </div>
    </PageContainer>
  )
}
