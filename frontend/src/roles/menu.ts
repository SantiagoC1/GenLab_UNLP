import type { IconName } from '../components/ui'
import type { Pantalla, RolId } from './pantallas'

/**
 * How the side menu of each role is grouped. Only the order and the names of the groups live here:
 * which screens exist, their titles and their routes still come from `PANTALLAS`. A screen that is
 * not listed goes to a last group, so a new screen is never lost from the menu.
 */
interface SectionDefinition {
  title: string
  rutas: string[]
}

const SECTIONS: Partial<Record<RolId, SectionDefinition[]>> = {
  administrador_general: [
    { title: 'Inicio', rutas: ['inicio'] },
    { title: 'Cuentas', rutas: ['alta-usuario'] },
    { title: 'Seguimiento', rutas: ['auditoria', 'tablero'] },
  ],
  gerente_medico: [
    { title: 'Inicio', rutas: ['inicio'] },
    { title: 'Configuración clínica', rutas: ['patologias', 'estrategia-cdss'] },
    { title: 'Cupones', rutas: ['generar-cupones', 'asignar-cupones-medicos'] },
    { title: 'Seguimiento', rutas: ['tablero'] },
  ],
  medico_tratante: [
    { title: 'Inicio', rutas: ['inicio'] },
    { title: 'Estudios', rutas: ['estudios', 'alta-estudio', 'resultado', 'reanalisis'] },
    { title: 'Pacientes', rutas: ['alta-paciente', 'familiograma', 'historia-clinica'] },
    { title: 'Cupones', rutas: ['asignar-cupon'] },
  ],
  paciente: [
    { title: 'Inicio', rutas: ['inicio'] },
    { title: 'Mis estudios', rutas: ['estudios', 'resultado', 'historia-clinica'] },
    {
      title: 'Pagos y cobertura',
      rutas: ['cobertura', 'pago', 'pagar-con-mercadopago', 'demanda'],
    },
    { title: 'Turnos', rutas: ['turno', 'turnos', 'documentos'] },
  ],
  administrativo_laboratorio: [
    { title: 'Inicio', rutas: ['inicio'] },
    { title: 'Presupuestos y pagos', rutas: ['presupuestos', 'autorizaciones'] },
    {
      title: 'Muestras y lotes',
      rutas: ['datos-crudos', 'lotes', 'retiro-fedex', 'ubicacion-muestra', 'remuestreo'],
    },
    { title: 'Herramientas', rutas: ['simuladores'] },
  ],
}

const OTHER_SECTION = 'Otras pantallas'

/** The icon of each entry of the menu, shown alone when the menu is collapsed. */
const ICONS: Record<string, IconName> = {
  'administrador_general/inicio': 'home',
  'gerente_medico/inicio': 'home',
  'medico_tratante/inicio': 'home',
  'paciente/inicio': 'home',
  'administrativo_laboratorio/inicio': 'home',
  'transportista/inicio': 'home',
  'bioinformatico/inicio': 'home',
  'administrador_general/alta-usuario': 'userPlus',
  'administrador_general/auditoria': 'shield',
  'administrador_general/tablero': 'chart',
  'gerente_medico/patologias': 'flask',
  'gerente_medico/estrategia-cdss': 'sliders',
  'gerente_medico/generar-cupones': 'tag',
  'gerente_medico/asignar-cupones-medicos': 'users',
  'gerente_medico/tablero': 'chart',
  'medico_tratante/estudios': 'clipboard',
  'medico_tratante/alta-paciente': 'userPlus',
  'medico_tratante/alta-estudio': 'flask',
  'medico_tratante/familiograma': 'users',
  'medico_tratante/asignar-cupon': 'tag',
  'medico_tratante/resultado': 'file',
  'medico_tratante/reanalisis': 'refresh',
  'medico_tratante/historia-clinica': 'activity',
  'paciente/estudios': 'clipboard',
  'paciente/historia-clinica': 'activity',
  'paciente/cobertura': 'shield',
  'paciente/pago': 'card',
  'paciente/pagar-con-mercadopago': 'card',
  'paciente/demanda': 'file',
  'paciente/turno': 'calendar',
  'paciente/turnos': 'calendar',
  'paciente/documentos': 'file',
  'paciente/resultado': 'download',
  'administrativo_laboratorio/presupuestos': 'card',
  'administrativo_laboratorio/autorizaciones': 'shield',
  'administrativo_laboratorio/datos-crudos': 'inbox',
  'administrativo_laboratorio/lotes': 'box',
  'administrativo_laboratorio/retiro-fedex': 'truck',
  'administrativo_laboratorio/ubicacion-muestra': 'mapPin',
  'administrativo_laboratorio/remuestreo': 'refresh',
  'administrativo_laboratorio/simuladores': 'sliders',
  'transportista/orden-del-dia': 'mapPin',
  'transportista/retiro-de-muestras': 'box',
  'transportista/entrega-de-muestras': 'truck',
  'bioinformatico/estudios-disponibles': 'inbox',
  'bioinformatico/analisis': 'flask',
}

export function menuIcon(screen: Pick<Pantalla, 'rol' | 'ruta'>): IconName {
  return ICONS[`${screen.rol}/${screen.ruta}`] ?? 'circle'
}

export interface MenuGroup {
  /** `null` when the role has one group only: a title over every link would say nothing. */
  title: string | null
  items: Pantalla[]
}

/** The visible screens of a role, grouped for the side menu. */
export function menuGroups(rol: RolId, screens: Pantalla[]): MenuGroup[] {
  const visible = screens.filter((screen) => screen.rol === rol && !screen.oculta)
  const definitions = SECTIONS[rol] ?? [{ title: OTHER_SECTION, rutas: [] }]
  const used = new Set<string>()

  const groups: MenuGroup[] = definitions
    .map((definition) => ({
      title: definition.title as string | null,
      items: definition.rutas.flatMap((ruta) => {
        const screen = visible.find((candidate) => candidate.ruta === ruta)
        if (!screen) return []
        used.add(ruta)
        return [screen]
      }),
    }))
    .filter((group) => group.items.length > 0)

  const left = visible.filter((screen) => !used.has(screen.ruta))
  if (left.length > 0) {
    const extra = groups.find((group) => group.title === OTHER_SECTION)
    if (extra) extra.items.push(...left)
    else groups.push({ title: OTHER_SECTION, items: left })
  }
  return groups.length === 1 ? [{ title: null, items: groups[0].items }] : groups
}
