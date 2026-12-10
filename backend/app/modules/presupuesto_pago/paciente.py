"""What the patient can do with their own studies: coverage, payment and reauthorization."""

import re
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as PlazoVencido
from datetime import UTC, datetime
from typing import TYPE_CHECKING
from urllib.parse import unquote

from app.core.config import get_settings
from app.core.enums import EstadoEstudio
from app.core.errors import BusinessRuleError, InvalidIntegration
from app.documentos.pdf import MAX_UPLOAD_BYTES, is_pdf
from app.integrations.avisos import AvisosIntegracion
from app.integrations.cupones import CuponesError, CuponesIntegracion
from app.integrations.obras_sociales import ObrasSocialesError, ObrasSocialesIntegracion
from app.modules.auditoria.service import record_audit_safely
from app.modules.cupones.repositorio import RepositorioCupones
from app.modules.presupuesto_pago.importes import convertir_a_ars, importe_ars, total_pagado_ars
from app.modules.presupuesto_pago.repositorio import (
    PENDIENTE,
    AsientoFinanciero,
    Cobertura,
    CuponAplicado,
    EstudioParaPresupuesto,
    RepositorioEstudios,
)
from app.modules.presupuesto_pago.schemas import (
    CoberturaSalida,
    CuponAplicadoSalida,
    DemandaEnviadaSalida,
    EstudioDelPacienteSalida,
    ObraSocialSalida,
    PagoRealizadoSalida,
    PagoSalida,
)

if TYPE_CHECKING:
    from app.modules.facturacion.servicio import FacturacionServicio

INTEGRACION_OBRAS_SOCIALES = "obras_sociales"
INTEGRACION_CUPONES = "cupones"
VIGENTE = "Vigente"
# Who receives the notice when a court decision arrives. [assumption] A role label: resolving it
# to real addresses belongs to the notices module (M9).
DESTINO_ADMINISTRATIVO = "administrativo_laboratorio"
# The coupon PDFs the platform issues print the code after the label "Código:".
CODIGO_EN_EL_PDF = re.compile(rb"C.digo:\s*([A-Za-z0-9_-]{3,64})")


def pago_simulado_disponible() -> bool:
    """The simulated payment exists only while Mercado Pago is the simulator. It is decided by the
    backend configuration (`INTEGRACION_MERCADOPAGO`), never by the client."""
    return get_settings().integracion_mercadopago != "real"


def importe_con_descuento(importe_usd: int, descuento: int) -> int:
    """Applies the percentage and rounds to whole dollars (half up)."""
    return (importe_usd * (100 - descuento) + 50) // 100


CANAL_AVISO = "email"
METODO_PAGO_SIMULADO = "simulado"


def llamar_obras_sociales(operacion, *args, **kwargs):
    """Calls the obras sociales module. What it refuses is a domain error with its own message;
    a module that does not answer is 503 (M10-RF3)."""
    try:
        return operacion(*args, **kwargs)
    except ObrasSocialesError as error:
        raise BusinessRuleError(
            error.message, status_code=error.status_code, code=error.code
        ) from None
    except Exception:
        raise InvalidIntegration(INTEGRACION_OBRAS_SOCIALES) from None


# The listing of obras sociales that fills the screen: a page of this size, never more than
# `OBRAS_SOCIALES_MAXIMAS` of them, and it may take `LISTADO_PLAZO_SECONDS` at most.
LISTADO_POR_PAGINA = 50
OBRAS_SOCIALES_MAXIMAS = 100
LISTADO_PLAZO_SECONDS = 15.0


def llamar_con_plazo(operacion, plazo: float, *args, **kwargs):
    """Like `llamar_obras_sociales`, but a module that is still silent after `plazo` seconds is
    a friendly 503 instead of a screen that hangs."""
    ejecutor = ThreadPoolExecutor(max_workers=1)
    try:
        futuro = ejecutor.submit(llamar_obras_sociales, operacion, *args, **kwargs)
        try:
            return futuro.result(timeout=plazo)
        except PlazoVencido:
            raise InvalidIntegration(INTEGRACION_OBRAS_SOCIALES) from None
    finally:
        # The slow call is left to finish by itself: nobody waits for it.
        ejecutor.shutdown(wait=False)


def avisar(avisos: AvisosIntegracion, destinatario: str, mensaje: str) -> bool:
    """A failing notice never undoes the operation that triggered it."""
    try:
        return avisos.enviar_aviso(destinatario, CANAL_AVISO, mensaje)
    except Exception:
        return False


def notify_study_safely(
    integration: AvisosIntegracion,
    recipient: str,
    message: str,
    study_id: int,
    event_key: str,
) -> bool:
    """Notify a study event without reverting the completed operation."""
    try:
        return integration.notify_study(
            recipient=recipient,
            message=message,
            study_id=study_id,
            event_key=event_key,
        )
    except Exception:
        return False


def notify_role_safely(
    integration: AvisosIntegracion,
    role: str,
    message: str,
    study_id: int,
    event_key: str | None = None,
) -> bool:
    """Notify a role without reverting the completed operation."""
    try:
        return integration.notify_role(
            role=role,
            message=message,
            study_id=study_id,
            event_key=event_key,
        )
    except Exception:
        return False


class PacienteServicio:
    def __init__(
        self,
        repositorio: RepositorioEstudios,
        obras_sociales: ObrasSocialesIntegracion,
        avisos: AvisosIntegracion,
        cupones: CuponesIntegracion,
        repositorio_cupones: RepositorioCupones,
        facturacion: "FacturacionServicio | None" = None,
    ):
        # Sin facturación (por ejemplo en pruebas viejas) el pago funciona igual, sin factura.
        self.facturacion = facturacion
        self.repositorio = repositorio
        self.obras_sociales = obras_sociales
        self.avisos = avisos
        self.cupones = cupones
        self.repositorio_cupones = repositorio_cupones

    # --- reading --------------------------------------------------------------------------

    def listar_estudios(self, contacto: str) -> list[EstudioDelPacienteSalida]:
        estudios = self.repositorio.listar_de_paciente(contacto)
        pagados = [e.id for e in estudios if e.estado != EstadoEstudio.CREADO]
        # The newest entry of each study is the one that shows how it was paid.
        asientos: dict[int, AsientoFinanciero] = {}
        for asiento in reversed(self.repositorio.listar_asientos_de_estudios(pagados)):
            asientos[asiento.estudio_id] = asiento
        return [self._salida(e, asientos.get(e.id)) for e in estudios]

    def listar_obras_sociales(self, buscar: str | None = None) -> list[ObraSocialSalida]:
        items = llamar_con_plazo(
            self.obras_sociales.listar_obras_sociales,
            LISTADO_PLAZO_SECONDS,
            por_pagina=LISTADO_POR_PAGINA,
            buscar=buscar,
        )
        return [
            ObraSocialSalida(id=o.id, nombre=o.nombre, cobertura=round(o.porcentaje))
            for o in items[:OBRAS_SOCIALES_MAXIMAS]
        ]

    # --- M4-RF3 and M4-RF4: choose the social security coverage -----------------------------

    def elegir_cobertura(
        self,
        contacto: str,
        estudio_id: int,
        obra_social: str | None = None,
        obra_social_id: str | None = None,
        usuario_id: str | None = None,
    ) -> EstudioDelPacienteSalida:
        estudio = self.estudio_del_paciente(contacto, estudio_id)
        self._exigir_presupuesto_sin_resolver(estudio)
        if estudio.cobertura is not None:
            raise BusinessRuleError(
                "El estudio ya está a la espera de la autorización de la obra social."
                if estudio.cobertura.estado == PENDIENTE
                else "Ya elegiste una cobertura para este estudio.",
                code="cobertura_ya_elegida",
            )

        # The id of the module is what identifies the obra social; the name is only the way
        # the screens that do not send the id yet still work.
        lista = llamar_obras_sociales(self.obras_sociales.listar_obras_sociales)
        elegida = next(
            (
                o
                for o in lista
                if (o.id == obra_social_id if obra_social_id else o.nombre == obra_social)
            ),
            None,
        )
        if elegida is None:
            raise BusinessRuleError(
                "Tu obra social no figura en la lista: solo podés pagar de forma particular.",
                code="obra_social_no_listada",
            )

        ahora = datetime.now(UTC)
        solicitud = llamar_obras_sociales(
            self.obras_sociales.crear_solicitud,
            elegida.id,
            estudio.paciente,
            ahora.date().isoformat(),
            estudio.id,
        )

        cobertura = Cobertura(
            obra_social=elegida.nombre,
            porcentaje=round(elegida.porcentaje),
            identificador_externo=solicitud.id,
            elegida_en=ahora,
            obra_social_id=elegida.id,
            url_autorizar=solicitud.url_autorizar,
            url_rechazar=solicitud.url_rechazar,
        )
        # The study stays in Creado until the administrative user records the answer.
        guardado = self.repositorio.guardar_cobertura(estudio.id, cobertura)
        record_audit_safely(
            "estudio",
            str(estudio.id),
            "modificacion",
            usuario_id,
            {"cambio": "cobertura", "obra_social": cobertura.obra_social},
        )
        return self._salida(guardado)

    # --- M4-RF5 and M4-RF9: private payment, simulated --------------------------------------

    def pagar(
        self, contacto: str, estudio_id: int, metodo: str, usuario_id: str | None = None
    ) -> PagoSalida:
        estudio = self.estudio_del_paciente(contacto, estudio_id)
        self.exigir_pago_posible(estudio)

        original, importe, codigo = self.preparar_cobro(estudio)
        # With the real Mercado Pago nothing is marked as paid without a payment, so the simulated
        # one is refused. A study the coupon leaves at zero has nothing to charge: it still closes.
        if importe > 0 and not pago_simulado_disponible():
            raise BusinessRuleError(
                "El pago simulado no está disponible. Pagá el estudio con Mercado Pago.",
                code="pago_simulado_no_disponible",
            )

        informado = False
        if codigo is not None:
            self.informar_uso_del_cupon(codigo)
            informado = True

        ahora = datetime.now(UTC)

        # Nothing is recorded before this point.
        estudio = self.repositorio.cambiar_estado(
            estudio.id, EstadoEstudio.PAGADO, ahora, usuario_id
        )

        asiento = self.repositorio.registrar_asiento(estudio, importe, metodo, ahora, codigo)
        self.facturar(estudio.id, asiento, ahora, usuario_id)

        avisado = notify_study_safely(
            integration=self.avisos,
            recipient=estudio.contacto_paciente,
            message=(
                f"Recibimos el pago de su estudio (USD {importe}). "
                "Ya puede sacar su turno de extracción."
            ),
            study_id=estudio.id,
            event_key=f"payment-{estudio.id}",
        )

        return PagoSalida(
            estudio_id=estudio.id,
            estado=estudio.estado,
            importe_original_usd=original,
            importe_usd=asiento.importe_usd,
            importe_original_ars=float(convertir_a_ars(original)),
            importe_ars=float(convertir_a_ars(asiento.importe_usd)),
            total_pagado_ars=total_pagado_ars(asiento.importe_usd, None, None),
            cupon=codigo,
            cupon_informado=informado,
            metodo=asiento.metodo,
            pagado_en=asiento.fecha,
            paciente_avisado=avisado,
        )

    def facturar(
        self,
        estudio_id: int,
        asiento: AsientoFinanciero,
        fecha: datetime,
        usuario_id: str | None,
    ) -> None:
        """Pide la factura del pago. Nunca falla: el pago ya está asentado."""
        if self.facturacion is not None:
            self.facturacion.facturar_pago(
                estudio_id, asiento.id, asiento.importe_usd, fecha, usuario_id
            )

    def preparar_cobro(self, estudio: EstudioParaPresupuesto) -> tuple[int, int, str | None]:
        """What the study costs: the budget, what is charged and the coupon that gives the discount.

        Returns `(original_usd, amount_usd, coupon_code)`. The coupon may have been used or
        expired since it was applied, so the coupons module is asked again.
        """
        original = estudio.presupuesto_importe_usd
        if original is None:
            raise BusinessRuleError("El estudio todavía no tiene el presupuesto emitido.")
        if estudio.cupon_aplicado is None:
            return original, original, None
        cupon = self._validar_cupon(estudio.cupon_aplicado.codigo)
        if cupon["estado"] != VIGENTE:
            self.repositorio.guardar_cupon_aplicado(estudio.id, None)
            raise BusinessRuleError(
                f"El cupón {cupon['codigo']} ya no está Vigente ({cupon['estado']}): "
                "se mantiene el importe original.",
                code="cupon_no_vigente",
            )
        return original, importe_con_descuento(original, cupon["descuento"]), cupon["codigo"]

    def informar_uso_del_cupon(self, codigo: str) -> None:
        """M4-RF6: the use is reported to the coupons module. Nothing is recorded if it fails."""
        conocido = self.repositorio_cupones.obtener(codigo)
        try:
            self.cupones.marcar_cupon_usado(
                codigo, None if conocido is None else conocido.paciente_id
            )
        except CuponesError as error:
            raise BusinessRuleError(
                error.message, status_code=error.status_code, code=error.code
            ) from None
        except Exception:
            raise InvalidIntegration(INTEGRACION_CUPONES) from None
        self.repositorio_cupones.marcar_usado(codigo)

    # --- M4-RF6: apply a discount coupon ------------------------------------------------------

    def aplicar_cupon(
        self, contacto: str, estudio_id: int, codigo: str, usuario_id: str | None = None
    ) -> CuponAplicadoSalida:
        estudio = self.estudio_del_paciente(contacto, estudio_id)
        self.exigir_pago_posible(estudio)
        codigo = codigo.strip()

        conocido = self.repositorio_cupones.obtener(codigo)
        # A coupon the platform handed out can only be used by the patient who received it.
        if conocido is not None and conocido.paciente != contacto:
            raise BusinessRuleError(
                "Ese cupón no está asignado a tu cuenta.", code="cupon_de_otro_paciente"
            )

        cupon = self._validar_cupon(codigo)
        if cupon["estado"] != VIGENTE:
            # The reason is shown and the original amount is kept.
            raise BusinessRuleError(
                f"El cupón {codigo} no se puede aplicar: su estado es {cupon['estado']}.",
                code="cupon_no_vigente",
            )
        aplicado = CuponAplicado(cupon["codigo"], cupon["descuento"])
        self.repositorio.guardar_cupon_aplicado(estudio.id, aplicado)
        record_audit_safely(
            "estudio",
            str(estudio.id),
            "modificacion",
            usuario_id,
            {
                "cambio": "cupon_aplicado",
                "codigo": aplicado.codigo,
                "descuento": aplicado.descuento,
            },
        )
        return self._cupon_salida(estudio, aplicado)

    def aplicar_cupon_con_pdf(
        self, contacto: str, estudio_id: int, contenido: bytes, usuario_id: str | None = None
    ) -> CuponAplicadoSalida:
        self.exigir_pdf(contenido)
        encontrado = CODIGO_EN_EL_PDF.search(contenido)
        if encontrado is None:
            raise BusinessRuleError(
                "No se encontró el código del cupón en el PDF. Probá ingresando el código.",
                status_code=422,
                code="cupon_sin_codigo",
            )
        return self.aplicar_cupon(contacto, estudio_id, encontrado.group(1).decode(), usuario_id)

    @staticmethod
    def exigir_pdf(contenido: bytes) -> None:
        """Only real PDFs are accepted, whatever the name or the declared type says."""
        if not contenido:
            raise BusinessRuleError("El archivo está vacío.", status_code=422)
        if len(contenido) > MAX_UPLOAD_BYTES:
            raise BusinessRuleError("El archivo pesa más de 5 MB.", status_code=413)
        if not is_pdf(contenido):
            raise BusinessRuleError(
                "El archivo no es un PDF.", status_code=422, code="archivo_no_pdf"
            )

    # --- M4-RF8: request the reauthorization with a court decision ---------------------------

    def enviar_demanda(
        self,
        contacto: str,
        estudio_id: int,
        contenido: bytes,
        nombre: str | None,
        usuario_id: str | None = None,
    ) -> DemandaEnviadaSalida:
        estudio = self.estudio_del_paciente(contacto, estudio_id)
        cobertura = estudio.cobertura

        if estudio.estado != EstadoEstudio.RECHAZADO or cobertura is None:
            raise BusinessRuleError(
                "Solo se puede pedir la reautorización de un estudio Rechazado.",
                code="estudio_no_rechazado",
            )

        if cobertura.tiene_demanda:
            raise BusinessRuleError(
                "Ya enviaste la demanda: el laboratorio está revisando la reautorización.",
                code="demanda_ya_enviada",
            )

        self.exigir_pdf(contenido)

        # Submit the court decision to the external module before
        # persisting it locally.
        if cobertura.identificador_externo:
            solicitud = llamar_obras_sociales(
                self.obras_sociales.cargar_demanda,
                cobertura.identificador_externo,
                contenido,
            )

            cobertura.url_autorizar = solicitud.url_autorizar or cobertura.url_autorizar

            cobertura.url_rechazar = solicitud.url_rechazar or cobertura.url_rechazar

        cobertura.demanda = contenido

        cobertura.demanda_nombre = (unquote(nombre or "").strip() or "demanda.pdf")[:120]

        cobertura.demanda_en = datetime.now(UTC)

        self.repositorio.guardar_cobertura(
            estudio.id,
            cobertura,
        )

        record_audit_safely(
            "estudio",
            str(estudio.id),
            "modificacion",
            usuario_id,
            {"cambio": "demanda"},
        )

        notified = notify_role_safely(
            integration=self.avisos,
            role=DESTINO_ADMINISTRATIVO,
            message=(
                f"{estudio.paciente} adjuntó una demanda para pedir "
                f"la reautorización del estudio {estudio.id} "
                f"({cobertura.obra_social})."
            ),
            study_id=estudio.id,
        )

        return DemandaEnviadaSalida(
            estudio_id=estudio.id,
            estado=estudio.estado,
            demanda_nombre=cobertura.demanda_nombre,
            administrativo_avisado=notified,
        )

    def quitar_cupon(
        self, contacto: str, estudio_id: int, usuario_id: str | None = None
    ) -> EstudioDelPacienteSalida:
        estudio = self.estudio_del_paciente(contacto, estudio_id)
        aplicado = estudio.cupon_aplicado
        guardado = self.repositorio.guardar_cupon_aplicado(estudio.id, None)
        if aplicado is not None:
            record_audit_safely(
                "estudio",
                str(estudio.id),
                "modificacion",
                usuario_id,
                {"cambio": "cupon_quitado", "codigo": aplicado.codigo},
            )
        return self._salida(guardado)

    def _validar_cupon(self, codigo: str) -> dict:
        try:
            # The module may have restarted and forgotten a coupon the platform still holds.
            conocido = self.repositorio_cupones.obtener(codigo)
            if conocido is not None:
                self.cupones.recordar_cupones([conocido.para_el_modulo()])
            return self.cupones.validar_cupon(codigo)
        except CuponesError as error:
            raise BusinessRuleError(
                error.message, status_code=error.status_code, code=error.code
            ) from None
        except Exception:
            raise InvalidIntegration(INTEGRACION_CUPONES) from None

    @staticmethod
    def _cupon_salida(estudio: EstudioParaPresupuesto, cupon: CuponAplicado) -> CuponAplicadoSalida:
        con_descuento = importe_con_descuento(estudio.presupuesto_importe_usd, cupon.descuento)
        return CuponAplicadoSalida(
            codigo=cupon.codigo,
            descuento=cupon.descuento,
            importe_original_usd=estudio.presupuesto_importe_usd,
            importe_con_descuento_usd=con_descuento,
            importe_original_ars=float(convertir_a_ars(estudio.presupuesto_importe_usd)),
            importe_con_descuento_ars=float(convertir_a_ars(con_descuento)),
        )

    @staticmethod
    def exigir_pago_posible(estudio: EstudioParaPresupuesto) -> None:
        if not estudio.tiene_presupuesto:
            raise BusinessRuleError("El estudio todavía no tiene el presupuesto emitido.")
        if estudio.estado in (EstadoEstudio.PAGADO, EstadoEstudio.AUTORIZADO):
            # M4-RF9: an Autorizado study is authorized and paid.
            raise BusinessRuleError(
                f"El estudio ya está {estudio.estado.value}: no hay nada más para pagar.",
                code="estudio_ya_pago",
            )
        if estudio.estado != EstadoEstudio.CREADO:
            raise BusinessRuleError(
                f"El estudio está {estudio.estado.value}: no admite el pago particular."
            )
        if estudio.cobertura is not None:
            # [assumption] P8: after choosing or being refused by the obra social there is no
            # private payment until the business answers.
            raise BusinessRuleError(
                "El estudio tiene una cobertura por obra social: no admite el pago particular.",
                code="cobertura_en_curso",
            )

    # --- helpers --------------------------------------------------------------------------

    def estudio_del_paciente(self, contacto: str, estudio_id: int) -> EstudioParaPresupuesto:
        estudio = self.repositorio.obtener(estudio_id)
        # Someone else's study looks the same as a missing one.
        if estudio is None or estudio.contacto_paciente != contacto:
            raise BusinessRuleError("No existe el estudio.", status_code=404)
        return estudio

    @staticmethod
    def _exigir_presupuesto_sin_resolver(estudio: EstudioParaPresupuesto) -> None:
        if not estudio.tiene_presupuesto:
            raise BusinessRuleError("El estudio todavía no tiene el presupuesto emitido.")
        if estudio.estado != EstadoEstudio.CREADO:
            raise BusinessRuleError(
                f"El estudio ya está {estudio.estado.value}: no admite elegir la cobertura."
            )

    @classmethod
    def _salida(
        cls, estudio: EstudioParaPresupuesto, asiento: AsientoFinanciero | None = None
    ) -> EstudioDelPacienteSalida:
        cobertura = estudio.cobertura
        return EstudioDelPacienteSalida(
            id=estudio.id,
            estado=estudio.estado,
            cantidad_genes=len(estudio.genes),
            importe_usd=estudio.presupuesto_importe_usd,
            importe_ars=importe_ars(estudio.presupuesto_importe_usd),
            pago=None if asiento is None else cls._pago_salida(asiento),
            cupon_aplicado=None
            if estudio.cupon_aplicado is None
            else cls._cupon_salida(estudio, estudio.cupon_aplicado),
            cobertura=None
            if cobertura is None
            else CoberturaSalida(
                obra_social=cobertura.obra_social,
                porcentaje=cobertura.porcentaje,
                estado=cobertura.estado,
                motivo_rechazo=cobertura.motivo_rechazo,
                demanda_enviada=cobertura.tiene_demanda,
                demanda_nombre=cobertura.demanda_nombre,
            ),
        )

    @staticmethod
    def _pago_salida(asiento: AsientoFinanciero) -> PagoRealizadoSalida:
        return PagoRealizadoSalida(
            importe_usd=asiento.importe_usd,
            importe_ars=float(convertir_a_ars(asiento.importe_usd)),
            cupon=asiento.cupon,
            metodo=asiento.metodo,
            cuotas=asiento.cuotas,
            valor_cuota=asiento.valor_cuota,
            total_pagado_ars=total_pagado_ars(
                asiento.importe_usd, asiento.cuotas, asiento.valor_cuota
            ),
            pagado_en=asiento.fecha,
        )
