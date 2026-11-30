import LaboratorioExtraccionSimulador from './simuladores/LaboratorioExtraccionSimulador'
import { PageHeader } from '../../components/PageHeader'

export default function SimuladoresPantalla() {
  return (
    <section>
      <PageHeader title="Simuladores de actores externos" reference="M10-RF4" />
      <div className="mt-6 space-y-10">
        <LaboratorioExtraccionSimulador />
      </div>
    </section>
  )
}
