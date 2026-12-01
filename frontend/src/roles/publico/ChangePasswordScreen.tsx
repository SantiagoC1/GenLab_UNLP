import { Navigate } from 'react-router-dom'
import { ChangePasswordForm } from '../../components/ChangePasswordForm'
import { PageHeader } from '../../components/PageHeader'
import { isDevAuth } from '../../lib/session'
import { useRol } from '../rol-context'

/** Única pantalla para activar la cuenta y para cambiar la contraseña. */
export default function ChangePasswordScreen() {
  const { session } = useRol()
  if (!session && !isDevAuth()) return <Navigate to="/ingresar" replace />

  return (
    <section>
      <PageHeader
        title="Cambiar la contraseña"
        description="Para seguir tenés que reemplazar la contraseña inicial. Si el paciente es menor de edad, lo hace su padre o madre."
      />
      <ChangePasswordForm />
    </section>
  )
}
