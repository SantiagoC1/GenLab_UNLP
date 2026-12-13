from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response

from app.core.enums import Rol
from app.core.security import require_role
from app.integrations.avisos import AvisosIntegracion, obtener_avisos
from app.modules.avisos.servicio import build_study_notifications
from app.modules.presupuesto_pago.repositorio import RepositorioEstudios
from app.modules.presupuesto_pago.repositorio import obtener_repositorio as obtener_estudios
from app.modules.turnos import reglas
from app.modules.turnos.remuestreos import RepositorioRemuestreos
from app.modules.turnos.remuestreos import obtener_repositorio as obtener_remuestreos
from app.modules.turnos.repositorio import RepositorioTurnos, obtener_repositorio
from app.modules.turnos.repositorio_supabase import RepositorioTurnosSupabase
from app.modules.turnos.schemas import (
    AgendaSalida,
    CancelacionSalida,
    EstudioHabilitadoSalida,
    EstudioRemuestreableSalida,
    InasistenciaSalida,
    LaboratorioSalida,
    MuestraRecibidaSalida,
    NotificacionMuestraEntrada,
    RemuestreoAdministrativoEntrada,
    RemuestreoPorAdnEntrada,
    RemuestreoSalida,
    ReservarEntrada,
    TurnoSalida,
    TurnosLibresSalida,
)
from app.modules.turnos.servicio import TurnosServicio

# Turnos y documentos: el paciente, sobre sus propios estudios.
exigir_paciente = require_role(Rol.PACIENTE)
UsuarioPaciente = Annotated[dict, Depends(exigir_paciente)]
# The extraction labs do not work inside the platform: the administrative user reports what they
# tell us (absences, samples). [assumption] P3: who registers an absence is still open.
exigir_administrativo = require_role(Rol.ADMINISTRATIVO_LABORATORIO)
administrativo = [Depends(exigir_administrativo)]
exigir_bioinformatico = require_role(Rol.BIOINFORMATICO)


def obtener_servicio(
    turnos: Annotated[RepositorioTurnos, Depends(obtener_repositorio)],
    estudios: Annotated[RepositorioEstudios, Depends(obtener_estudios)],
    avisos: Annotated[AvisosIntegracion, Depends(obtener_avisos)],
    ahora: Annotated[datetime, Depends(reglas.ahora)],
    remuestreos: Annotated[RepositorioRemuestreos, Depends(obtener_remuestreos)],
) -> TurnosServicio:
    if isinstance(turnos, RepositorioTurnosSupabase):
        avisos = build_study_notifications(avisos)

    return TurnosServicio(turnos, estudios, avisos, ahora, remuestreos)


Servicio = Annotated[TurnosServicio, Depends(obtener_servicio)]

# M6. Turno y extracción
router = APIRouter(prefix="/turnos", tags=["turnos"])


@router.get("/ping")
def ping() -> dict[str, str]:
    """Prueba de humo del router. Se borra cuando el paquete tenga endpoints reales."""
    return {"modulo": "turnos"}


@router.get("/laboratorios", dependencies=[Depends(exigir_paciente)])
def listar_laboratorios(
    servicio: Servicio, provincia: Annotated[str | None, Query(max_length=60)] = None
) -> list[LaboratorioSalida]:
    """Los laboratorios de extracción del país, con el próximo turno libre de cada uno."""
    return servicio.listar_laboratorios(provincia)


@router.get("/laboratorios/{laboratorio_id}/turnos-libres", dependencies=[Depends(exigir_paciente)])
def listar_turnos_libres(
    laboratorio_id: int, fecha: date, servicio: Servicio
) -> TurnosLibresSalida:
    """Turnos libres de un laboratorio en un día, generados por la regla (M6-RF2)."""
    return servicio.turnos_libres(laboratorio_id, fecha)


@router.get("/habilitados")
def listar_estudios_habilitados(
    usuario: UsuarioPaciente, servicio: Servicio
) -> list[EstudioHabilitadoSalida]:
    """Estudios del paciente que pueden sacar turno (M6-RF3)."""
    return servicio.estudios_habilitados(usuario["email"])


@router.post("/reservas", status_code=201)
def reservar_turno(
    datos: ReservarEntrada, usuario: UsuarioPaciente, servicio: Servicio
) -> TurnoSalida:
    """Reserva el turno, pasa el estudio a Turno sacado y programa el recordatorio por mail."""
    return servicio.reservar(
        usuario["email"], datos.estudio_id, datos.laboratorio_id, datos.inicio, usuario["id"]
    )


@router.get("/mis-turnos")
def listar_mis_turnos(usuario: UsuarioPaciente, servicio: Servicio) -> list[TurnoSalida]:
    return servicio.mis_turnos(usuario["email"])


def _pdf(contenido: bytes, nombre: str) -> Response:
    return Response(
        contenido,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{nombre}"'},
    )


@router.get("/{turno_id}/orden-extraccion")
def descargar_orden_de_extraccion(
    turno_id: int, usuario: UsuarioPaciente, servicio: Servicio
) -> Response:
    """Orden de extracción: fecha, hora, laboratorio e indicaciones previas."""
    return _pdf(
        servicio.orden_de_extraccion(usuario["email"], turno_id), f"orden-extraccion-{turno_id}.pdf"
    )


@router.get("/{turno_id}/consentimiento-informado")
def descargar_consentimiento_informado(
    turno_id: int, usuario: UsuarioPaciente, servicio: Servicio
) -> Response:
    """Consentimiento informado para imprimir. El firmado se entrega en papel."""
    return _pdf(
        servicio.consentimiento_informado(usuario["email"], turno_id),
        "consentimiento-informado.pdf",
    )


@router.post("/{turno_id}/cancelar")
def cancelar_turno(
    turno_id: int, usuario: UsuarioPaciente, servicio: Servicio
) -> CancelacionSalida:
    """Cancela un turno futuro sin costo y devuelve el estudio al estado previo.

    Si la hora del turno ya pasó, no se cancela: se registra como inasistencia.
    """
    return servicio.cancelar(usuario["email"], turno_id, usuario["id"])


@router.get("/agenda", dependencies=administrativo)
def ver_agenda_de_los_laboratorios(servicio: Servicio) -> list[AgendaSalida]:
    """Turnos Programados de los laboratorios (para el simulador del laboratorio de extracción)."""
    return servicio.agenda()


@router.post("/{turno_id}/inasistencia", dependencies=administrativo)
def registrar_inasistencia(turno_id: int, servicio: Servicio) -> InasistenciaSalida:
    """Registra la inasistencia, avisa la cantidad acumulada y habilita una nueva reserva."""
    return servicio.registrar_inasistencia(turno_id)


@router.post("/notificaciones-muestra", dependencies=administrativo)
def recibir_notificacion_de_muestra(
    datos: NotificacionMuestraEntrada,
    usuario: Annotated[dict, Depends(exigir_administrativo)],
    servicio: Servicio,
) -> MuestraRecibidaSalida:
    """El laboratorio de extracción informa la muestra de sangre tomada: estudio y volumen en ml.

    Toda muestra de sangre recibida pasa a Listo para retirar; el volumen solo se registra. [assumption] Hasta definir cómo se
    autentica el bot de Telegram (P7) el endpoint exige la sesión del administrativo, que es quien
    usa el simulador.
    """
    return servicio.recibir_muestra(datos.estudio_id, datos.volumen_ml, usuario["id"])


@router.post("/estudios/{estudio_id}/remuestreo")
def solicitar_remuestreo_por_adn(
    estudio_id: int,
    datos: RemuestreoPorAdnEntrada,
    usuario: Annotated[dict, Depends(exigir_bioinformatico)],
    servicio: Servicio,
) -> RemuestreoSalida:
    """Request a new sample without additional cost for insufficient DNA."""
    return servicio.solicitar_remuestreo_por_adn(
        estudio_id=estudio_id,
        detalle=datos.detalle,
        usuario_id=usuario["id"],
        expected_analysis_id=datos.expected_analysis_id,
    )


@router.get("/estudios/remuestreables", dependencies=administrativo)
def listar_estudios_remuestreables(servicio: Servicio) -> list[EstudioRemuestreableSalida]:
    """Estudios En viaje a Corea o En el área de bioinformática, con su remuestreo pendiente."""
    return servicio.estudios_remuestreables()


@router.post("/estudios/{estudio_id}/remuestreo-administrativo")
def solicitar_remuestreo_por_administrativo(
    estudio_id: int,
    datos: RemuestreoAdministrativoEntrada,
    usuario: Annotated[dict, Depends(exigir_administrativo)],
    servicio: Servicio,
) -> RemuestreoSalida:
    """El administrativo pide un remuestreo sin costo, por mala calidad o por ADN insuficiente.

    Solo desde En viaje a Corea o En el área de bioinformática, y si el estudio no tiene ya
    un remuestreo pendiente. El estudio vuelve a Turno sacado.
    """
    return servicio.solicitar_remuestreo_por_administrativo(
        estudio_id, datos.motivo, datos.detalle, usuario["id"]
    )
