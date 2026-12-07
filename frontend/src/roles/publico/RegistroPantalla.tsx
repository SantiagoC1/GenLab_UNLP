import { useMutation, useQuery } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { Alert } from '../../components/Alert'
import { ErrorState } from '../../components/ErrorState'
import { Button } from '../../components/Button'
import { PageHeader } from '../../components/PageHeader'
import { PersonFields } from '../../components/PersonFields'
import { TextField } from '../../components/TextField'
import { getCatalogs, register } from '../../lib/access'
import {
  EMPTY_PERSON,
  toPayload,
  validateNewPassword,
  validatePerson,
  type Errors,
  type PersonData,
} from '../../lib/validation'
import type { Rol } from '../roles'

// M1-RF1. The carrier is created by the general administrator.
const SELF_SIGNUP_ROLES: readonly Rol[] = [
  'medico_tratante',
  'administrativo_laboratorio',
  'bioinformatico',
  'gerente_medico',
]

/**
 * Scenario 1 · M1-RF1 to RF3. The account is created pending: it cannot sign in until the
 * general administrator approves it, so this screen opens no session.
 */
export default function RegistroPantalla() {
  const [person, setPerson] = useState<PersonData>(EMPTY_PERSON)
  const [password, setPassword] = useState('')
  const [errors, setErrors] = useState<Errors>({})

  const catalogs = useQuery({ queryKey: ['catalogs'], queryFn: getCatalogs })
  const signUp = useMutation({
    mutationFn: () => register({ ...toPayload(person), password }),
  })

  const change = <K extends keyof PersonData>(field: K, value: PersonData[K]) =>
    setPerson((current) => ({ ...current, [field]: value }))

  const submit = (event: FormEvent) => {
    event.preventDefault()
    const found = validatePerson(person)
    const passwordError = validateNewPassword(password)
    if (passwordError) found.password = passwordError
    setErrors(found)
    if (Object.keys(found).length === 0) signUp.mutate()
  }

  if (signUp.isSuccess) {
    return (
      <section>
        <PageHeader title="Registro enviado" />
        <Alert kind="success" className="mt-6">
          Tu cuenta quedó pendiente de aprobación. El administrador general la tiene que aprobar
          antes de que puedas ingresar.
        </Alert>
        <p className="mt-4 text-sm text-muted">
          <Link to="/ingresar" className="text-brand underline">
            Ir a ingresar
          </Link>
        </p>
      </section>
    )
  }

  return (
    <section>
      <PageHeader title="Registrarse" />

      <form onSubmit={submit} noValidate className="mt-6 space-y-4">
        {signUp.error && <Alert kind="error">{signUp.error.message}</Alert>}
        {catalogs.isError && (
          <ErrorState onRetry={() => void catalogs.refetch()} retrying={catalogs.isFetching}>
            No pudimos cargar el catálogo de especialidades.
          </ErrorState>
        )}
        <PersonFields
          values={person}
          errors={errors}
          roles={SELF_SIGNUP_ROLES}
          catalogs={catalogs.data}
          onChange={change}
        />
        <TextField
          label="Contraseña"
          type="password"
          autoComplete="new-password"
          value={password}
          error={errors.password}
          hint="Al menos 8 caracteres."
          onChange={(e) => setPassword(e.target.value)}
        />
        <Button type="submit" loading={signUp.isPending}>
          Registrarme
        </Button>
        <p className="text-sm text-muted">
          ¿Ya tenés cuenta?{' '}
          <Link to="/ingresar" className="text-brand underline">
            Ingresá
          </Link>
        </p>
      </form>
    </section>
  )
}
