import { Navigate } from 'react-router-dom'
import { ChangePasswordForm } from '../../components/ChangePasswordForm'
import { isDevAuth } from '../../lib/session'
import { useRol } from '../rol-context'

/** Única pantalla para activar la cuenta y para cambiar la contraseña. */
export default function ChangePasswordScreen() {
  const { session } = useRol()
  if (!session && !isDevAuth()) return <Navigate to="/ingresar" replace />

  return (
    <section>
      <h1 className="text-xl font-semibold text-slate-900 sm:text-2xl">Cambiar la contraseña</h1>
      <p className="mt-1 text-sm text-slate-500">
        Para seguir tenés que reemplazar la contraseña inicial. Si el paciente es menor de edad, lo
        hace su padre o madre.
      </p>
      <ChangePasswordForm />
    </section>
  )
}
