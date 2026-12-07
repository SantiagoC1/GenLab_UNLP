import base64
import json
from datetime import UTC, datetime
from hashlib import sha256

from app.core.enums import Rol
from app.core.errors import BusinessRuleError, InvalidIntegration
from app.documentos import qr as qr_code
from app.integrations.avisos import AvisosIntegracion
from app.integrations.cupones import CuponesError, CuponesIntegracion
from app.modules.cupones.documento import documento_pdf, qr_de
from app.modules.cupones.repositorio import (
    Cupon,
    Medico,
    RepositorioCupones,
    RepositorioMedicos,
    RepositorioPacientes,
)
from app.modules.cupones.schemas import (
    AsignacionAPacienteSalida,
    AsignacionSalida,
    CuponSalida,
    MedicoSalida,
    MisCuponesMedicoSalida,
    PacienteSalida,
)

INTEGRACION = "cupones"
VIGENTE = "Vigente"

def coupon_event_key(
    event: str,
    codes: list[str],
) -> str:
    payload = json.dumps(
        sorted(codes),
        ensure_ascii=False,
        separators=(",", ":"),
    )

    digest = sha256(
        payload.encode("utf-8")
    ).hexdigest()

    return f"coupon-{event}-{digest}"

class CuponesServicio:
    def __init__(
        self,
        repositorio: RepositorioCupones,
        cupones: CuponesIntegracion,
        avisos: AvisosIntegracion,
        medicos: RepositorioMedicos,
        pacientes: RepositorioPacientes,
    ):
        self.repositorio = repositorio
        self.cupones = cupones
        self.avisos = avisos
        self.medicos = medicos
        self.pacientes = pacientes

    # --- M5-RF1 and M5-RF5: generate coupons -------------------------------------------------

    def generar(
        self, descuento: int, cantidad: int, gerente_id: str | None = None
    ) -> list[CuponSalida]:
        # The module may have restarted: it has to know the coupons already stored to number
        # the new ones after them.
        self.cupones.recordar_cupones([c.para_el_modulo() for c in self.repositorio.listar()])
        nuevos = self._modulo(self.cupones.obtener_cupones, descuento, cantidad, gerente_id)

        ahora = datetime.now(UTC)
        guardados = [
            Cupon(c["codigo"], c.get("descuento", descuento), c["estado"], ahora) for c in nuevos
        ]
        # Only what the module accepted is shown: a rejection above leaves nothing stored.
        self.repositorio.guardar_nuevos(guardados)
        return [self.salida(c) for c in guardados]

    def listar(self) -> list[CuponSalida]:
        return [self.salida(c) for c in self.repositorio.listar()]

    # --- M5-RF2: assign coupons to a treating doctor -----------------------------------------

    def buscar_medicos(self, texto: str) -> list[MedicoSalida]:
        return [MedicoSalida(**vars(m)) for m in self.medicos.buscar(texto)]

    def asignar_a_medico(
        self, contacto_medico: str, codigos: list[str], gerente_id: str | None = None
    ) -> AsignacionSalida:
        medico = self.medicos.obtener(contacto_medico)
        if medico is None:
            raise BusinessRuleError("No existe el médico tratante.", status_code=404)

        cupones = []
        for codigo in codigos:
            cupon = self.repositorio.obtener(codigo)
            if cupon is None:
                raise BusinessRuleError(f"No existe el cupón {codigo}.", status_code=404)
            if cupon.medico is not None or cupon.paciente is not None:
                raise BusinessRuleError(
                    f"El cupón {codigo} ya está asignado.", code="cupon_ya_asignado"
                )
            cupones.append(cupon)
        # The validity belongs to the coupons module: nothing is assigned unless all are valid.
        for cupon in cupones:
            if self._estado_en_el_modulo(cupon) != VIGENTE:
                raise BusinessRuleError(
                    f"El cupón {cupon.codigo} no está Vigente.", code="cupon_no_vigente"
                )

        # The module first, coupon by coupon. If one is refused, the ones it already accepted stay
        # assigned here too, so both sides tell the same.
        aceptados = []
        try:
            for codigo in codigos:
                self._modulo(self.cupones.asignar_cupon_a_medico, codigo, medico.id, gerente_id)
                aceptados.append(codigo)
        finally:
            if aceptados:
                self.repositorio.asignar_a_medico(aceptados, medico.contacto)
        return AsignacionSalida(
            medico=MedicoSalida(**vars(medico)),
            codigos=codigos,
            medico_avisado=self._avisar_al_medico(
                medico,
                codigos,
            ),
        )

    # --- M5-RF3 and M5-RF4: the doctor gives a coupon to a patient ---------------------------

    def cupones_del_medico(self, contacto_medico: str) -> MisCuponesMedicoSalida:
        disponibles = self.repositorio.listar_de_medico(contacto_medico)
        return MisCuponesMedicoSalida(
            cantidad=len(disponibles), cupones=[self.salida(c) for c in disponibles]
        )

    def pacientes_del_medico(self, contacto_medico: str) -> list[PacienteSalida]:
        return [
            PacienteSalida(contacto=p.contacto, nombre=p.nombre)
            for p in self.pacientes.listar_de_medico(contacto_medico)
        ]

    def cupones_del_paciente(self, contacto_paciente: str) -> list[CuponSalida]:
        return [self.salida(c) for c in self.repositorio.listar_de_paciente(contacto_paciente)]

    def asignar_a_paciente(
        self,
        contacto_medico: str,
        contacto_paciente: str,
        codigo: str,
        medico_id: str | None = None,
    ) -> AsignacionAPacienteSalida:
        disponibles = self.repositorio.listar_de_medico(contacto_medico)
        if not disponibles:
            raise BusinessRuleError("No tenés cupones para asignar.", code="sin_cupones")
        cupon = next((c for c in disponibles if c.codigo == codigo), None)
        if cupon is None:
            raise BusinessRuleError(
                "Ese cupón no está entre tus cupones disponibles.", code="cupon_no_disponible"
            )
        paciente = self.pacientes.obtener(contacto_paciente, contacto_medico)
        if paciente is None or paciente.medico != contacto_medico:
            raise BusinessRuleError("No existe el paciente.", status_code=404)
        if self._estado_en_el_modulo(cupon) != VIGENTE:
            raise BusinessRuleError(
                f"El cupón {cupon.codigo} no está Vigente.", code="cupon_no_vigente"
            )

        self._modulo(self.cupones.asignar_cupon_a_paciente, cupon.codigo, paciente.id, medico_id)
        asignado = self.repositorio.asignar_a_paciente(cupon.codigo, paciente.contacto)
        return AsignacionAPacienteSalida(
            paciente=PacienteSalida(
                contacto=paciente.contacto,
                nombre=paciente.nombre,
            ),
            cupon=self.salida(asignado),
            disponibles=len(disponibles) - 1,
            paciente_avisado=self._avisar(
                recipient=paciente.contacto,
                message=(
                    f"Su médico le asignó un cupón de descuento "
                    f"del {asignado.descuento}% "
                    "para el pago de su estudio."
                ),
                event_key=coupon_event_key(
                    "patient",
                    [asignado.codigo],
                ),
            ),
        )

    def _avisar(
        self,
        recipient: str,
        message: str,
        event_key: str,
    ) -> bool:
        try:
            return self.avisos.notify_user(
                recipient=recipient,
                message=message,
                event_key=event_key,
            )
        except Exception:
            return False

    def _estado_en_el_modulo(self, cupon: Cupon) -> str:
        self._modulo(self.cupones.recordar_cupones, [cupon.para_el_modulo()])
        estado = self._modulo(self.cupones.validar_cupon, cupon.codigo)["estado"]
        if estado == "Inexistente":
            raise BusinessRuleError(
                f"El módulo de cupones no conoce el cupón {cupon.codigo}.",
                status_code=404,
                code="cupon_inexistente",
            )
        return estado

    @staticmethod
    def _modulo(operacion, *args):
        """Calls the coupons module. What it refuses is a domain error with its own message;
        a module that does not answer is 503 (M10-RF3)."""
        try:
            return operacion(*args)
        except CuponesError as error:
            prefijo = "El módulo de cupones rechazó la solicitud: "
            raise BusinessRuleError(
                prefijo + error.message if error.code == "cupones_rechazados" else error.message,
                status_code=error.status_code,
                code=error.code,
            ) from None
        except Exception:
            raise InvalidIntegration(INTEGRACION) from None

    def _avisar_al_medico(
        self,
        medico: Medico,
        codes: list[str],
    ) -> bool:
        count = len(codes)

        message = (
            f"El gerente médico le asignó {count} "
            f"{'cupón' if count == 1 else 'cupones'} "
            "de descuento para entregar a sus pacientes."
        )

        return self._avisar(
            recipient=medico.contacto,
            message=message,
            event_key=coupon_event_key(
                "doctor",
                codes,
            ),
        )

    def pdf(self, codigo: str, usuario: dict) -> bytes:
        cupon = self.repositorio.obtener(codigo)
        # Whoever does not hold the coupon sees the same as a missing one.
        if cupon is None or not self._puede_ver(cupon, usuario):
            raise BusinessRuleError("No existe el cupón.", status_code=404)
        return documento_pdf(cupon)

    @staticmethod
    def _puede_ver(cupon: Cupon, usuario: dict) -> bool:
        rol, email = usuario["role"], usuario["email"]
        return (
            rol == Rol.GERENTE_MEDICO
            or (rol == Rol.MEDICO_TRATANTE and cupon.medico == email)
            or (rol == Rol.PACIENTE and cupon.paciente == email)
        )

    @staticmethod
    def salida(cupon: Cupon) -> CuponSalida:
        modules = qr_de(cupon.codigo)
        return CuponSalida(
            codigo=cupon.codigo,
            descuento=cupon.descuento,
            estado=cupon.estado,
            pdf_url=f"/cupones/{cupon.codigo}/pdf",
            qr=None
            if modules is None
            else "data:image/svg+xml;base64,"
            + base64.b64encode(qr_code.to_svg(modules).encode()).decode(),
            medico=cupon.medico,
            paciente=cupon.paciente,
        )
