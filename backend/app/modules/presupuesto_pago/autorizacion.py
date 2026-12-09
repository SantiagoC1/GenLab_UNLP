"""The administrative user records the answer of the obra social (M4-RF7)."""

from datetime import UTC, datetime

from app.core.enums import EstadoEstudio
from app.core.errors import BusinessRuleError
from app.integrations.avisos import AvisosIntegracion
from app.integrations.obras_sociales import (
    AUTORIZADA,
    ObrasSocialesIntegracion,
    Solicitud,
)
from app.integrations.obras_sociales import RECHAZADA as RECHAZADA_EN_EL_MODULO
from app.modules.auditoria.service import record_audit_safely
from app.modules.presupuesto_pago.paciente import (
    llamar_obras_sociales,
    notify_study_safely,
)
from app.modules.presupuesto_pago.repositorio import (
    AUTORIZADO,
    PENDIENTE,
    RECHAZADO,
    Cobertura,
    EstudioParaPresupuesto,
    RepositorioEstudios,
)
from app.modules.presupuesto_pago.schemas import (
    AutorizacionPendienteSalida,
    AutorizacionRegistradaSalida,
    EstadoSolicitudSalida,
)

NO_ENCONTRADO = "No existe el estudio."


class AutorizacionServicio:
    def __init__(
        self,
        repositorio: RepositorioEstudios,
        avisos: AvisosIntegracion,
        obras_sociales: ObrasSocialesIntegracion,
    ):
        self.repositorio = repositorio
        self.avisos = avisos
        self.obras_sociales = obras_sociales

    def listar_pendientes(self) -> list[AutorizacionPendienteSalida]:
        return [
            AutorizacionPendienteSalida(
                estudio_id=e.id,
                paciente=e.paciente,
                obra_social=e.cobertura.obra_social,
                porcentaje=e.cobertura.porcentaje,
                importe_usd=e.presupuesto_importe_usd,
                estado_estudio=e.estado,
                motivo_rechazo=e.cobertura.motivo_rechazo,
                con_demanda=e.cobertura.tiene_demanda,
                demanda_nombre=e.cobertura.demanda_nombre,
            )
            for e in self.repositorio.listar_con_cobertura()
            if self.espera_respuesta(e)
        ]

    def registrar_respuesta(
        self,
        estudio_id: int,
        resultado: str,
        motivo: str | None,
        usuario_id: str | None = None,
        porcentaje: float | None = None,
    ) -> AutorizacionRegistradaSalida:
        """The administrative user records the answer of the obra social.

        The module is told first (its URL, and the motivo when it is a rejection); only if it
        accepts, the state is saved here. For a court decision the percentage the administrative
        user gives replaces the default one of the obra social.
        """
        estudio = self.repositorio.obtener(estudio_id)
        if estudio is None:
            raise BusinessRuleError(NO_ENCONTRADO, status_code=404)
        if not self.espera_respuesta(estudio):
            raise BusinessRuleError(
                "El estudio no tiene una autorización de la obra social pendiente.",
                code="sin_autorizacion_pendiente",
            )

        solicitud = self._resolver_en_el_modulo(estudio, resultado, motivo, porcentaje)
        if resultado == AUTORIZADO:
            # What the module answers is what counts: its percentage, not the one of the list.
            if solicitud is not None and solicitud.porcentaje is not None:
                porcentaje = solicitud.porcentaje
            return self._aplicar_autorizacion(estudio, porcentaje, usuario_id)
        return self._aplicar_rechazo(estudio, motivo.strip(), usuario_id)

    def actualizar_estado(
        self, estudio_id: int, usuario_id: str | None = None
    ) -> EstadoSolicitudSalida:
        """Asks the module for the state of the request and, if the obra social already answered
        (for example somebody used its URL directly), records it here as if it had been
        registered."""
        estudio = self.repositorio.obtener(estudio_id)
        if estudio is None:
            raise BusinessRuleError(NO_ENCONTRADO, status_code=404)
        cobertura = estudio.cobertura
        if cobertura is None or not cobertura.identificador_externo:
            raise BusinessRuleError(
                "El estudio no tiene una solicitud en el módulo de obras sociales.",
                code="sin_solicitud",
            )
        solicitud = llamar_obras_sociales(
            self.obras_sociales.consultar_estado, cobertura.identificador_externo
        )

        cambio = False
        if solicitud.estado == AUTORIZADA and estudio.estado in (
            EstadoEstudio.CREADO,
            EstadoEstudio.RECHAZADO,
        ):
            self._aplicar_autorizacion(estudio, solicitud.porcentaje, usuario_id)
            cambio = True
        elif solicitud.estado == RECHAZADA_EN_EL_MODULO and (
            estudio.estado == EstadoEstudio.CREADO
            or (estudio.estado == EstadoEstudio.RECHAZADO and cobertura.tiene_demanda)
        ):
            motivo = solicitud.motivo_rechazo or "Rechazado por la obra social."
            self._aplicar_rechazo(estudio, motivo, usuario_id)
            cambio = True
        actual = self.repositorio.obtener(estudio_id)
        return EstadoSolicitudSalida(
            estudio_id=estudio_id,
            estado_estudio=actual.estado,
            estado_solicitud=solicitud.estado,
            porcentaje=None if solicitud.porcentaje is None else round(solicitud.porcentaje),
            motivo_rechazo=solicitud.motivo_rechazo,
            demandas_presentadas=solicitud.demandas_presentadas,
            actualizado=cambio,
        )

    def descargar_demanda(self, estudio_id: int) -> tuple[str, bytes]:
        estudio = self.repositorio.obtener(estudio_id)
        if estudio is None:
            raise BusinessRuleError(NO_ENCONTRADO, status_code=404)
        cobertura = estudio.cobertura
        if cobertura is None or not cobertura.tiene_demanda:
            raise BusinessRuleError("El estudio no tiene una demanda adjunta.", status_code=404)
        contenido = self.repositorio.obtener_demanda(estudio.id)
        if contenido is None:
            raise BusinessRuleError("El estudio no tiene una demanda adjunta.", status_code=404)
        return cobertura.demanda_nombre, contenido

    # --- helpers --------------------------------------------------------------------------

    def _resolver_en_el_modulo(
        self,
        estudio: EstudioParaPresupuesto,
        resultado: str,
        motivo: str | None,
        porcentaje: float | None,
    ) -> Solicitud | None:
        """Calls the URL of the request. A coverage stored before the module kept its URLs has
        none: it is answered here only."""
        cobertura = estudio.cobertura
        con_demanda = cobertura.tiene_demanda
        solicitud_id = cobertura.identificador_externo
        if resultado == AUTORIZADO:
            if not cobertura.url_autorizar:
                return None
            if con_demanda:
                return llamar_obras_sociales(
                    self.obras_sociales.autorizar_demanda,
                    cobertura.url_autorizar,
                    porcentaje,
                    solicitud_id,
                )
            return llamar_obras_sociales(
                self.obras_sociales.autorizar, cobertura.url_autorizar, porcentaje, solicitud_id
            )
        if not cobertura.url_rechazar:
            return None
        operacion = (
            self.obras_sociales.rechazar_demanda if con_demanda else self.obras_sociales.rechazar
        )
        return llamar_obras_sociales(
            operacion, cobertura.url_rechazar, motivo.strip(), solicitud_id
        )

    def _aplicar_autorizacion(
        self, estudio: EstudioParaPresupuesto, porcentaje: float | None, usuario_id: str | None
    ) -> AutorizacionRegistradaSalida:
        ahora = datetime.now(UTC)
        cobertura = estudio.cobertura
        # The state model rejects the change if it is not valid, before anything is written.
        estudio = self.repositorio.cambiar_estado(
            estudio.id, EstadoEstudio.AUTORIZADO, ahora, usuario_id
        )
        cobertura.estado, cobertura.motivo_rechazo = AUTORIZADO, None
        if porcentaje is not None:
            cobertura.porcentaje = round(porcentaje)
        # M4-RF9: Autorizado means authorized and paid. [assumption] P14: the whole budget is
        # recorded, whatever the coverage percentage, until the business defines the rest.
        self.repositorio.registrar_asiento(
            estudio,
            estudio.presupuesto_importe_usd,
            f"obra_social ({cobertura.obra_social})",
            ahora,
        )
        mensaje = (
            f"La obra social {cobertura.obra_social} autorizó su estudio. "
            "Ya puede sacar su turno de extracción."
        )
        return self._cerrar(estudio, cobertura, AUTORIZADO, None, mensaje, ahora, usuario_id)

    def _aplicar_rechazo(
        self, estudio: EstudioParaPresupuesto, motivo: str, usuario_id: str | None
    ) -> AutorizacionRegistradaSalida:
        ahora = datetime.now(UTC)
        cobertura = estudio.cobertura
        if estudio.estado != EstadoEstudio.RECHAZADO:
            estudio = self.repositorio.cambiar_estado(
                estudio.id, EstadoEstudio.RECHAZADO, ahora, usuario_id
            )
        cobertura.estado, cobertura.motivo_rechazo = RECHAZADO, motivo
        mensaje = (
            f"La obra social {cobertura.obra_social} rechazó su estudio. "
            f"Motivo: {motivo}. Si tiene una decisión judicial favorable, "
            "puede adjuntarla para pedir la reautorización."
        )
        return self._cerrar(estudio, cobertura, RECHAZADO, motivo, mensaje, ahora, usuario_id)

    def _cerrar(
        self,
        estudio: EstudioParaPresupuesto,
        cobertura: Cobertura,
        resultado: str,
        motivo: str | None,
        mensaje: str,
        ahora: datetime,
        usuario_id: str | None,
    ) -> AutorizacionRegistradaSalida:
        cobertura.resuelta_en = ahora
        cobertura.registrada_por = usuario_id

        # The court decision has been answered: a new one can be
        # attached after a new rejection.
        cobertura.demanda = cobertura.demanda_nombre = cobertura.demanda_en = None

        self.repositorio.guardar_cobertura(estudio.id, cobertura)

        details = {"cambio": "autorizacion", "resultado": resultado}
        if resultado == AUTORIZADO:
            details["porcentaje"] = cobertura.porcentaje
        record_audit_safely("estudio", str(estudio.id), "autorizacion", usuario_id, details)

        event_key = f"authorization-{estudio.id}-{ahora.isoformat()}"

        notified = notify_study_safely(
            integration=self.avisos,
            recipient=estudio.contacto_paciente,
            message=mensaje,
            study_id=estudio.id,
            event_key=event_key,
        )

        return AutorizacionRegistradaSalida(
            estudio_id=estudio.id,
            estado=estudio.estado,
            resultado=resultado,
            motivo=motivo,
            porcentaje=cobertura.porcentaje if resultado == AUTORIZADO else None,
            paciente_avisado=notified,
        )

    @staticmethod
    def espera_respuesta(estudio: EstudioParaPresupuesto) -> bool:
        """The answer is due for a new coverage, or for a rejected study with a court decision."""
        cobertura = estudio.cobertura
        if cobertura is None:
            return False
        nueva = estudio.estado == EstadoEstudio.CREADO and cobertura.estado == PENDIENTE
        con_demanda = estudio.estado == EstadoEstudio.RECHAZADO and cobertura.tiene_demanda
        return nueva or con_demanda
