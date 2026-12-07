"""Fake adapters shared by the tests of the budget, coupon and appointment modules."""

from decimal import Decimal

from app.integrations.avisos import (
    AvisoCreado,
    AvisosIntegracion,
    AvisosSimulador,
    DestinatarioAviso,
)
from app.integrations.mercadopago import (
    MercadoPagoError,
    MercadoPagoIntegracion,
    PagoNoEncontrado,
)
from app.integrations.obras_sociales import ObraSocial, ObrasSocialesIntegracion, Solicitud


class AvisosEspia(AvisosSimulador):
    """Records notifications while simulating the external email service."""

    def __init__(self):
        super().__init__()

        self.enviados: list[tuple[str, str, str]] = []

    def enviar_aviso(
        self,
        destinatario: str,
        canal: str,
        mensaje: str,
    ) -> bool:
        self.enviados.append(
            (destinatario, canal, mensaje)
        )

        return True

    def crear_aviso(
        self,
        asunto: str,
        mensaje: str,
        destinatarios: list[DestinatarioAviso],
        clave_idempotencia: str,
        referencia: str | None = None,
    ) -> AvisoCreado:
        result = super().crear_aviso(
            asunto=asunto,
            mensaje=mensaje,
            destinatarios=destinatarios,
            clave_idempotencia=clave_idempotencia,
            referencia=referencia,
        )

        if result.creado:
            for recipient in destinatarios:
                self.enviados.append(
                    (
                        recipient.destino,
                        recipient.canal,
                        mensaje,
                    )
                )

        return result

    def para(self, destinatario: str) -> list[str]:
        return [
            message
            for recipient, _, message in self.enviados
            if recipient == destinatario
        ]


class AvisosCaido(AvisosIntegracion):
    def enviar_aviso(self, destinatario: str, canal: str, mensaje: str) -> bool:
        raise ConnectionError("sin servicio")


class ObrasSocialesFalsa(ObrasSocialesIntegracion):
    """The obras sociales module under the control of the test: two obras sociales, requests that
    it keeps, and a record of every call (`llamadas`)."""

    OSDE = ObraSocial("os-osde", "OSDE", 80, "OSDE", "DEMO-001")
    SWISS = ObraSocial("os-swiss", "Swiss Medical", 60, "SMG", "DEMO-002")

    def __init__(self):
        self.altas: list[tuple[str, str, str, int]] = []
        self.llamadas: list[tuple] = []
        self.solicitudes: dict[str, Solicitud] = {}
        self.obras = {o.id: o for o in (self.OSDE, self.SWISS)}
        self._obra_de: dict[str, str] = {}

    def listar_obras_sociales(self, por_pagina: int = 100, buscar: str | None = None):
        self.llamadas.append(("listar", por_pagina, buscar))
        texto = (buscar or "").lower()
        return [o for o in self.obras.values() if texto in o.nombre.lower()]

    def crear_solicitud(self, obra_social_id, paciente, fecha, estudio_id) -> Solicitud:
        self.altas.append((obra_social_id, paciente, fecha, estudio_id))
        numero = len(self.altas)
        solicitud = Solicitud(
            f"SOL-{numero}",
            "pendiente",
            url_autorizar=f"https://modulo.test/simulacion/{numero:08d}-aaaa-bbbb-cccc-dddddddddddd/autorizar",
            url_rechazar=f"https://modulo.test/simulacion/{numero:08d}-aaaa-bbbb-cccc-dddddddddddd/rechazar",
        )
        self.solicitudes[solicitud.id] = solicitud
        self._obra_de[solicitud.id] = obra_social_id
        return solicitud

    def consultar_estado(self, solicitud_id: str) -> Solicitud:
        self.llamadas.append(("consultar", solicitud_id))
        return self.solicitudes.get(solicitud_id) or Solicitud(solicitud_id, "pendiente")

    def _resolver(self, estado, solicitud_id, porcentaje=None, motivo=None) -> Solicitud:
        actual = self.solicitudes.get(solicitud_id) or Solicitud(solicitud_id, "pendiente")
        obra = self.obras.get(self._obra_de.get(solicitud_id, ""), self.OSDE)
        resuelta = Solicitud(
            actual.id,
            estado,
            (porcentaje if porcentaje is not None else obra.porcentaje)
            if estado == "autorizada"
            else None,
            motivo,
            actual.demandas_presentadas,
            actual.url_autorizar,
            actual.url_rechazar,
        )
        self.solicitudes[actual.id] = resuelta
        return resuelta

    def autorizar(self, url, porcentaje=None, solicitud_id=None) -> Solicitud:
        self.llamadas.append(("autorizar", url, porcentaje))
        return self._resolver("autorizada", solicitud_id, porcentaje)

    def rechazar(self, url, motivo, solicitud_id=None) -> Solicitud:
        self.llamadas.append(("rechazar", url, motivo))
        return self._resolver("rechazada", solicitud_id, motivo=motivo)

    def cargar_demanda(self, solicitud_id, pdf) -> Solicitud:
        self.llamadas.append(("cargar_demanda", solicitud_id, len(pdf)))
        actual = self.solicitudes.get(solicitud_id) or Solicitud(solicitud_id, "rechazada")
        en_curso = Solicitud(
            actual.id,
            "demanda_en_curso",
            None,
            actual.motivo_rechazo,
            actual.demandas_presentadas + 1,
            actual.url_autorizar,
            actual.url_rechazar,
        )
        self.solicitudes[actual.id] = en_curso
        return en_curso

    def autorizar_demanda(self, url, porcentaje, solicitud_id=None) -> Solicitud:
        self.llamadas.append(("autorizar_demanda", url, porcentaje))
        return self._resolver("autorizada", solicitud_id, porcentaje)

    def rechazar_demanda(self, url, motivo, solicitud_id=None) -> Solicitud:
        self.llamadas.append(("rechazar_demanda", url, motivo))
        return self._resolver("rechazada", solicitud_id, motivo=motivo)


class MercadoPagoFalso(MercadoPagoIntegracion):
    """Mercado Pago under the control of the test: it records the charges it is asked to create
    and answers the payments the test has added."""

    def __init__(self):
        self.preferences: list[dict] = []
        self.payments: dict[str, dict] = {}
        self.queries: list[str] = []
        self.fail_create = False
        self.fail_get = False
        self.fail_search = False
        self.searches: list[str] = []

    def create_preference(self, **kwargs) -> dict:
        if self.fail_create:
            raise MercadoPagoError("Mercado Pago respondió 500.")
        self.preferences.append(kwargs)
        number = len(self.preferences)
        return {
            "id": f"PREF-{number}",
            "init_point": f"https://www.mercadopago.com/checkout/v1/redirect?pref_id=PREF-{number}",
        }

    def get_payment(self, payment_id: str) -> dict:
        self.queries.append(payment_id)
        if self.fail_get:
            raise MercadoPagoError("Mercado Pago respondió 500.")
        if payment_id not in self.payments:
            raise PagoNoEncontrado("Mercado Pago no tiene ese pago.")
        return dict(self.payments[payment_id])

    def search_payments(self, external_reference: str) -> list[dict]:
        self.searches.append(external_reference)
        if self.fail_search:
            raise MercadoPagoError("Mercado Pago respondió 500.")
        found = [p for p in self.payments.values() if p["external_reference"] == external_reference]
        return [dict(p) for p in reversed(found)]  # newest first: the last one added

    def add_payment(
        self,
        payment_id: str = "1001",
        *,
        status: str = "approved",
        reference: str | None = "genlab-study-1",
        amount: str = "1000.00",
        currency: str = "ARS",
        installments: int = 3,
        installment_amount: str | None = "333.33",
        payment_type: str = "credit_card",
        detail: str | None = None,
    ) -> dict:
        payment = {
            "id": payment_id,
            "status": status,
            "status_detail": detail or ("accredited" if status == "approved" else status),
            "external_reference": reference,
            "amount": Decimal(amount),
            "currency_id": currency,
            "installments": installments,
            "installment_amount": None
            if installment_amount is None
            else Decimal(installment_amount),
            "payment_method_id": "visa",
            "payment_type_id": payment_type,
        }
        self.payments[payment_id] = payment
        return payment
