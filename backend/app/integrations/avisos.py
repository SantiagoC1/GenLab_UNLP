"""Adaptador del módulo externo MA7 - Avisos por correo electrónico."""

import json
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from uuid import UUID, uuid4

import httpx

from app.core.config import get_settings
from app.core.errors import InvalidIntegration

INTEGRACION = "avisos"
ASUNTO_PREDETERMINADO = "Notificación de GenLab"
TIMEOUT_SECONDS = 15.0

ESTADOS_AVISO = frozenset(
    {
        "pendiente",
        "enviado",
        "parcial",
        "fallido",
    }
)

ESTADOS_ENVIO = frozenset(
    {
        "pendiente",
        "procesando",
        "enviado",
        "fallido",
    }
)

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@dataclass(frozen=True)
class AvisoCreado:
    id: str
    estado: str
    creado: bool


@dataclass(frozen=True)
class DestinatarioAviso:
    destino: str
    canal: str = "email"


class AvisosError(InvalidIntegration):
    """Error de comunicación o respuesta inválida de MA7."""

    def __init__(
        self,
        status_externo: int | None = None,
        resultado_incierto: bool = False,
    ):
        super().__init__(INTEGRACION)
        self.status_externo = status_externo
        self.resultado_incierto = resultado_incierto


def normalizar_canal(canal: str) -> str:
    canal = canal.strip().lower()

    if canal in {"mail", "email"}:
        return "email"

    raise ValueError("MA7 únicamente admite correo electrónico.")


def construir_pedido(
    asunto: str,
    mensaje: str,
    destinatarios: list[DestinatarioAviso],
    clave_idempotencia: str,
    referencia: str | None = None,
) -> dict:
    if not asunto.strip() or len(asunto) > 200:
        raise ValueError("El asunto debe tener entre 1 y 200 caracteres.")

    if not mensaje.strip() or len(mensaje) > 10000:
        raise ValueError("El mensaje debe tener entre 1 y 10000 caracteres.")

    if not clave_idempotencia.strip() or len(clave_idempotencia) > 200:
        raise ValueError("Clave de idempotencia inválida.")

    if not 1 <= len(destinatarios) <= 50:
        raise ValueError("Debe haber entre 1 y 50 destinatarios.")

    destinos = []

    for destinatario in destinatarios:
        canal = normalizar_canal(destinatario.canal)
        email = destinatario.destino.strip()

        if len(email) > 320 or not EMAIL_PATTERN.fullmatch(email):
            raise ValueError("Dirección de correo electrónico inválida.")

        destinos.append(
            {
                "canal": canal,
                "destino": email,
            }
        )

    pedido = {
        "asunto": asunto,
        "mensaje": mensaje,
        "referencia": referencia,
        "destinatarios": destinos,
    }

    if len(json.dumps(pedido, ensure_ascii=False).encode("utf-8")) > 65536:
        raise ValueError("El pedido supera los 64 KB permitidos.")

    return pedido


class AvisosIntegracion(ABC):
    """Contrato compatible con los módulos existentes."""

    @abstractmethod
    def enviar_aviso(
        self,
        destinatario: str,
        canal: str,
        mensaje: str,
    ) -> bool:
        """Indica si la solicitud de envío fue aceptada."""

    def notify_study(
        self,
        recipient: str,
        message: str,
        study_id: int,
        event_key: str,
    ) -> bool:
        return self.enviar_aviso(
            recipient,
            "email",
            message,
        )

    def notify_user(
        self,
        recipient: str,
        message: str,
        event_key: str,
    ) -> bool:
        return self.enviar_aviso(
            recipient,
            "email",
            message,
        )

    def notify_role(
        self,
        role: str,
        message: str,
        study_id: int,
        event_key: str | None = None,
    ) -> bool:
        """Notify the users associated with a role.

        With an `event_key` each user is notified at most once for that event.
        """
        return self.enviar_aviso(
            role,
            "email",
            message,
        )

    def crear_aviso(
        self,
        asunto: str,
        mensaje: str,
        destinatarios: list[DestinatarioAviso],
        clave_idempotencia: str,
        referencia: str | None = None,
    ) -> AvisoCreado:
        raise NotImplementedError

    def consultar_aviso(self, aviso_id: str) -> dict:
        raise NotImplementedError


class AvisosSimulador(AvisosIntegracion):
    """Simulador para desarrollo y pruebas sin enviar correos reales."""

    def __init__(self):
        self._avisos: dict[str, dict] = {}
        self._claves: dict[str, str] = {}

    def enviar_aviso(
        self,
        destinatario: str,
        canal: str,
        mensaje: str,
    ) -> bool:
        # Conserva el comportamiento histórico del simulador.
        return True

    def crear_aviso(
        self,
        asunto: str,
        mensaje: str,
        destinatarios: list[DestinatarioAviso],
        clave_idempotencia: str,
        referencia: str | None = None,
    ) -> AvisoCreado:
        pedido = construir_pedido(
            asunto,
            mensaje,
            destinatarios,
            clave_idempotencia,
            referencia,
        )

        if clave_idempotencia in self._claves:
            aviso_id = self._claves[clave_idempotencia]
            aviso = self._avisos[aviso_id]

            if aviso["pedido"] != pedido:
                raise AvisosError(status_externo=409)

            return AvisoCreado(
                id=aviso_id,
                estado=aviso["estado"],
                creado=False,
            )

        aviso_id = str(uuid4())

        self._claves[clave_idempotencia] = aviso_id

        self._avisos[aviso_id] = {
            "pedido": pedido,
            "estado": "pendiente",
        }

        return AvisoCreado(
            id=aviso_id,
            estado="pendiente",
            creado=True,
        )

    def consultar_aviso(self, aviso_id: str) -> dict:
        aviso = self._avisos.get(aviso_id)

        if aviso is None:
            raise AvisosError(status_externo=404)

        pedido = aviso["pedido"]

        return {
            "id": aviso_id,
            "asunto": pedido["asunto"],
            "estado": aviso["estado"],
            "envios": [
                {
                    "destino": destinatario["destino"],
                    "estado": "pendiente",
                    "intentos": 0,
                    "ultimo_error": None,
                }
                for destinatario in pedido["destinatarios"]
            ],
        }


class AvisosReal(AvisosIntegracion):
    """Cliente HTTP de la API real de MA7."""

    def __init__(self, client: httpx.Client | None = None):
        settings = get_settings()

        self.url = settings.avisos_url.rstrip("/")
        self.api_key = settings.avisos_api_key
        self._client = client

    def _request(
        self,
        method: str,
        path: str,
        *,
        pedido: dict | None = None,
        clave_idempotencia: str | None = None,
        expected_status: tuple[int, ...] = (200,),
    ) -> dict:
        if not self.url or not self.api_key:
            raise AvisosError()

        headers = {
            "X-API-Key": self.api_key,
            "Accept": "application/json",
        }

        if clave_idempotencia is not None:
            headers["Idempotency-Key"] = clave_idempotencia

        kwargs = {
            "headers": headers,
            "timeout": TIMEOUT_SECONDS,
            "follow_redirects": False,
        }

        if pedido is not None:
            headers["Content-Type"] = "application/json"
            kwargs["json"] = pedido

        try:
            if self._client is not None:
                response = self._client.request(
                    method,
                    f"{self.url}{path}",
                    **kwargs,
                )
            else:
                with httpx.Client() as client:
                    response = client.request(
                        method,
                        f"{self.url}{path}",
                        **kwargs,
                    )

        except httpx.RequestError:
            raise AvisosError(
                resultado_incierto=(method == "POST"),
            ) from None

        if response.status_code not in expected_status:
            raise AvisosError(
                status_externo=response.status_code,
                resultado_incierto=(method == "POST" and response.status_code >= 500),
            )

        try:
            data = response.json()

            if not isinstance(data, dict):
                raise ValueError

        except ValueError:
            raise AvisosError(
                status_externo=response.status_code,
                resultado_incierto=(method == "POST"),
            ) from None

        return data

    def crear_aviso(
        self,
        asunto: str,
        mensaje: str,
        destinatarios: list[DestinatarioAviso],
        clave_idempotencia: str,
        referencia: str | None = None,
    ) -> AvisoCreado:
        pedido = construir_pedido(
            asunto,
            mensaje,
            destinatarios,
            clave_idempotencia,
            referencia,
        )

        data = self._request(
            "POST",
            "/avisos",
            pedido=pedido,
            clave_idempotencia=clave_idempotencia,
            expected_status=(200, 202),
        )

        try:
            aviso_id = str(UUID(data["id"]))
            estado = data["estado"]
            creado = data["creado"]

            if estado not in ESTADOS_AVISO:
                raise ValueError

            if not isinstance(creado, bool):
                raise ValueError

        except (KeyError, ValueError, TypeError, AttributeError):
            raise AvisosError(
                resultado_incierto=True,
            ) from None

        return AvisoCreado(
            id=aviso_id,
            estado=estado,
            creado=creado,
        )

    def consultar_aviso(self, aviso_id: str) -> dict:
        aviso_id = str(UUID(aviso_id))

        data = self._request(
            "GET",
            f"/avisos/{aviso_id}",
        )

        try:
            if str(UUID(data["id"])) != aviso_id:
                raise ValueError

            if data["estado"] not in ESTADOS_AVISO:
                raise ValueError

            envios = data["envios"]

            if not isinstance(envios, list):
                raise ValueError

            for envio in envios:
                if envio["estado"] not in ESTADOS_ENVIO:
                    raise ValueError

        except (KeyError, ValueError, TypeError, AttributeError):
            raise AvisosError() from None

        return data

    def enviar_aviso(
        self,
        destinatario: str,
        canal: str,
        mensaje: str,
    ) -> bool:
        """Compatibilidad con los consumidores actuales.

        True significa que MA7 aceptó el pedido, no que
        el correo fue entregado.
        """
        try:
            aviso = self.crear_aviso(
                asunto=ASUNTO_PREDETERMINADO,
                mensaje=mensaje,
                destinatarios=[
                    DestinatarioAviso(
                        destino=destinatario,
                        canal=canal,
                    )
                ],
                clave_idempotencia=f"genlab-{uuid4()}",
            )

            return aviso.estado in {"pendiente", "enviado"}

        except (AvisosError, ValueError):
            return False


def obtener_avisos() -> AvisosIntegracion:
    if get_settings().integracion_avisos == "real":
        return AvisosReal()

    return AvisosSimulador()
