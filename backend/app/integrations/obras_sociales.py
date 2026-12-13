"""Adaptador del módulo externo MA6 (Obras sociales, Grupo 9).

The real client talks to the Edge Function of the other group. The header is `x-api-key` (the key
of the group, a server secret: never written in the code, in the logs, or in an answer).

How the module works (from its OpenAPI):

* `GET /obras-sociales` lists the obras sociales with an id (uuid) and a default percentage, with
  `pagina`, `por_pagina` (max 100) and `buscar`.
* `POST /solicitudes` creates the request in state `pendiente` and answers with two URLs
  (`urls_simulacion`) that simulate the answer of the obra social. The token inside each URL is
  the only credential of those two calls: they take no API key. **The tokens are secrets.** They
  are stored (never returned by our API or logged) and the call is rebuilt from the configured
  base URL plus `/simulacion/{token}/...`, so the host of the answer is never trusted.
* The same two URLs resolve a demanda: after `POST /solicitudes/{id}/demanda` the request is
  `demanda_en_curso` and can be authorized (with its own percentage) or rejected again.
* States: pendiente, autorizada, rechazada, demanda_en_curso.

Errors of the module and what they become here (`ObrasSocialesError`):

  400 VALIDACION             -> obra_social_datos_invalidos (422)
  404 on creating            -> obra_social_inexistente (404)
  404 elsewhere              -> solicitud_inexistente (404)
  409 on a demanda           -> demanda_no_admitida (409), or demanda_en_curso if one is open
  409 on authorize / reject  -> solicitud_ya_resuelta (409)
  413                        -> demanda_demasiado_grande (413)
  401, 5xx, timeout, network, unconfigured -> ObrasSocialesNoDisponible (the platform says 503,
                                              M10-RF3)

A write is never retried by itself: after a timeout the request is looked up first.
"""

import logging
import re
import time
import uuid
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field

import httpx

from app.core.config import get_settings

logger = logging.getLogger("genlab.obras_sociales")

TIMEOUT_SECONDS = 15.0
PAGE_SIZE = 100
# The module has a few hundred obras sociales at most: 4 pages of 100 are the most that is read.
MAX_PAGES = 4
# What the whole listing may take, however many pages it needs. A slow module is a 503, not a
# screen that hangs.
LISTADO_PLAZO_SECONDS = 15.0
PENDIENTE = "pendiente"
AUTORIZADA = "autorizada"
RECHAZADA = "rechazada"
DEMANDA_EN_CURSO = "demanda_en_curso"
# The two URLs that resolve a request: `/simulacion/{token}/autorizar` and `.../rechazar`.
_URL_DE_RESOLUCION = re.compile(r"/simulacion/([0-9a-fA-F-]{36})/(autorizar|rechazar)/?$")
_TOKEN_EN_LA_RUTA = re.compile(r"/simulacion/[0-9a-fA-F-]{36}/")


class _OcultarTokens(logging.Filter):
    """The HTTP libraries log the address of every request, and in the resolution calls the
    token is part of it. It is replaced before any handler sees the record."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            mensaje = record.getMessage()
        except Exception:
            return True
        ocultado = _TOKEN_EN_LA_RUTA.sub("/simulacion/<token>/", mensaje)
        if ocultado != mensaje:
            record.msg, record.args = ocultado, None
        return True


# A filter only sees what is logged to its own logger, not to its children.
for _nombre in ("httpx", "httpcore", "httpcore.http11", "httpcore.http2", "httpcore.connection"):
    _logger = logging.getLogger(_nombre)
    if not any(isinstance(f, _OcultarTokens) for f in _logger.filters):
        _logger.addFilter(_OcultarTokens())


@dataclass(frozen=True)
class ObraSocial:
    id: str
    nombre: str
    porcentaje: float
    sigla: str | None = None
    rnos: str | None = None


@dataclass(frozen=True)
class Solicitud:
    """A request for authorization, as the module tells it.

    The URLs carry the tokens that resolve it: they are secrets, so they are left out of the
    representation (`repr`) and never reach a log.
    """

    id: str
    estado: str
    porcentaje: float | None = None
    motivo_rechazo: str | None = None
    demandas_presentadas: int = 0
    url_autorizar: str | None = field(default=None, repr=False)
    url_rechazar: str | None = field(default=None, repr=False)


class ObrasSocialesError(Exception):
    """El módulo de obras sociales rechazó la solicitud.

    `code` and `status_code` are what the platform answers to its own client.
    """

    def __init__(self, message: str, code: str = "obras_sociales_rechazo", status_code: int = 502):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


class ObrasSocialesNoDisponible(Exception):
    """The module did not answer (network, timeout, 5xx), refuses our key (401) or is not set up."""


class ObrasSocialesTimeout(ObrasSocialesNoDisponible):
    """The request went out but the answer did not arrive: the write may have been applied."""


class ObrasSocialesIntegracion(ABC):
    """Interfaz que usa el resto del sistema. El contrato real puede cambiar sin tocar a los demás."""

    @abstractmethod
    def listar_obras_sociales(
        self, por_pagina: int = PAGE_SIZE, buscar: str | None = None
    ) -> list[ObraSocial]:
        """Devuelve: las obras sociales con su id y su porcentaje de cobertura por defecto."""

    @abstractmethod
    def crear_solicitud(
        self, obra_social_id: str, paciente: str, fecha: str, estudio_id: int
    ) -> Solicitud:
        """Da de alta la solicitud (pendiente). Devuelve el id externo y las dos URLs.

        `fecha` es AAAA-MM-DD.
        """

    @abstractmethod
    def consultar_estado(self, solicitud_id: str) -> Solicitud:
        """Devuelve: el estado actual de la solicitud."""

    @abstractmethod
    def autorizar(
        self, url: str, porcentaje: float | None = None, solicitud_id: str | None = None
    ) -> Solicitud:
        """Autoriza la solicitud con la URL que devolvió el alta.

        `solicitud_id` solo sirve para verificar tras un timeout.
        """

    @abstractmethod
    def rechazar(self, url: str, motivo: str, solicitud_id: str | None = None) -> Solicitud:
        """Rechaza la solicitud con la URL que devolvió el alta."""

    @abstractmethod
    def cargar_demanda(self, solicitud_id: str, pdf: bytes) -> Solicitud:
        """Presenta la demanda (PDF) sobre una solicitud rechazada."""

    @abstractmethod
    def autorizar_demanda(
        self, url: str, porcentaje: float | None, solicitud_id: str | None = None
    ) -> Solicitud:
        """Autoriza la demanda con la misma URL, con el porcentaje que reemplaza al por defecto."""

    @abstractmethod
    def rechazar_demanda(self, url: str, motivo: str, solicitud_id: str | None = None) -> Solicitud:
        """Rechaza la demanda con la misma URL (después se puede presentar otra)."""


# Cuentas del simulador (el módulo real guarda las suyas).
_SOLICITUDES: dict[str, Solicitud] = {}
_URLS: dict[str, str] = {}  # token -> solicitud id
_PORCENTAJES: dict[str, ObraSocial] = {}  # solicitud id -> its obra social
_OBRAS_SOCIALES = [
    ObraSocial("sim-ejemplo", "Obra social de ejemplo", 70, "EJEMPLO", "SIM-000"),
    ObraSocial("sim-osde", "OSDE", 80, "OSDE", "SIM-001"),
    ObraSocial("sim-swiss", "Swiss Medical", 60, "SMG", "SIM-002"),
    ObraSocial("sim-galeno", "Galeno", 50, "GALENO", "SIM-003"),
]
SIMULATOR_HOST = "https://obras-sociales.simulador"


def reiniciar_simulador() -> None:
    """Borra las solicitudes del simulador. Lo usan los tests."""
    _SOLICITUDES.clear()
    _URLS.clear()
    _PORCENTAJES.clear()


class ObrasSocialesSimulador(ObrasSocialesIntegracion):
    """Devuelve datos de ejemplo para desarrollar y demostrar sin depender de otro grupo.

    Keeps the requests in memory. After a restart it forgets them: a request it does not know is
    treated as pendiente, so what the platform stored still works.
    """

    def listar_obras_sociales(
        self, por_pagina: int = PAGE_SIZE, buscar: str | None = None
    ) -> list[ObraSocial]:
        texto = (buscar or "").strip().lower()
        return [
            o
            for o in _OBRAS_SOCIALES
            if not texto or texto in f"{o.nombre} {o.sigla} {o.rnos}".lower()
        ][:por_pagina]

    def crear_solicitud(
        self, obra_social_id: str, paciente: str, fecha: str, estudio_id: int
    ) -> Solicitud:
        if not any(o.id == obra_social_id for o in _OBRAS_SOCIALES):
            raise ObrasSocialesError(
                "La obra social indicada no existe.", "obra_social_inexistente", 404
            )
        token = str(uuid.uuid4())
        solicitud = Solicitud(
            id=f"OS-{len(_SOLICITUDES) + 1:04d}",
            estado=PENDIENTE,
            url_autorizar=f"{SIMULATOR_HOST}/simulacion/{token}/autorizar",
            url_rechazar=f"{SIMULATOR_HOST}/simulacion/{token}/rechazar",
        )
        _SOLICITUDES[solicitud.id] = solicitud
        _URLS[token] = solicitud.id
        # The obra social is remembered to answer with its percentage when it authorizes.
        _PORCENTAJES[solicitud.id] = next(o for o in _OBRAS_SOCIALES if o.id == obra_social_id)
        return solicitud

    def consultar_estado(self, solicitud_id: str) -> Solicitud:
        return _SOLICITUDES.get(solicitud_id) or Solicitud(solicitud_id, PENDIENTE)

    def autorizar(
        self, url: str, porcentaje: float | None = None, solicitud_id: str | None = None
    ) -> Solicitud:
        actual = self._abierta(url, solicitud_id)
        por_defecto = _PORCENTAJES.get(actual.id)
        resuelta = Solicitud(
            actual.id,
            AUTORIZADA,
            porcentaje
            if porcentaje is not None
            else (por_defecto.porcentaje if por_defecto else 70),
            None,
            actual.demandas_presentadas,
            actual.url_autorizar,
            actual.url_rechazar,
        )
        _SOLICITUDES[actual.id] = resuelta
        return resuelta

    def rechazar(self, url: str, motivo: str, solicitud_id: str | None = None) -> Solicitud:
        actual = self._abierta(url, solicitud_id)
        resuelta = Solicitud(
            actual.id,
            RECHAZADA,
            None,
            motivo,
            actual.demandas_presentadas,
            actual.url_autorizar,
            actual.url_rechazar,
        )
        _SOLICITUDES[actual.id] = resuelta
        return resuelta

    def cargar_demanda(self, solicitud_id: str, pdf: bytes) -> Solicitud:
        actual = self.consultar_estado(solicitud_id)
        if actual.estado != RECHAZADA and solicitud_id in _SOLICITUDES:
            raise ObrasSocialesError(
                "Solo se puede presentar una demanda sobre una solicitud rechazada.",
                "demanda_en_curso" if actual.estado == DEMANDA_EN_CURSO else "demanda_no_admitida",
                409,
            )
        en_curso = Solicitud(
            solicitud_id,
            DEMANDA_EN_CURSO,
            None,
            actual.motivo_rechazo,
            actual.demandas_presentadas + 1,
            actual.url_autorizar,
            actual.url_rechazar,
        )
        _SOLICITUDES[solicitud_id] = en_curso
        return en_curso

    def autorizar_demanda(
        self, url: str, porcentaje: float | None, solicitud_id: str | None = None
    ) -> Solicitud:
        return self.autorizar(url, porcentaje, solicitud_id)

    def rechazar_demanda(self, url: str, motivo: str, solicitud_id: str | None = None) -> Solicitud:
        return self.rechazar(url, motivo, solicitud_id)

    @staticmethod
    def _abierta(url: str, solicitud_id: str | None) -> Solicitud:
        """The request the URL belongs to, if it can still be resolved."""
        encontrado = _URL_DE_RESOLUCION.search(url or "")
        known = _URLS.get(encontrado.group(1)) if encontrado else None
        actual = _SOLICITUDES.get(known or solicitud_id or "")
        if actual is None:
            return Solicitud(solicitud_id or "OS-0000", PENDIENTE)
        if actual.estado not in (PENDIENTE, DEMANDA_EN_CURSO):
            raise ObrasSocialesError(
                f"La solicitud ya fue {actual.estado}.", "solicitud_ya_resuelta", 409
            )
        return actual


class ObrasSocialesReal(ObrasSocialesIntegracion):
    """Cliente de la API de obras sociales del Grupo 9."""

    def __init__(self, transport: httpx.BaseTransport | None = None):
        self._transport = transport

    # --- the operations --------------------------------------------------------------------

    def listar_obras_sociales(
        self, por_pagina: int = PAGE_SIZE, buscar: str | None = None
    ) -> list[ObraSocial]:
        por_pagina = max(1, min(por_pagina, PAGE_SIZE))
        obras: list[ObraSocial] = []
        limite = time.monotonic() + LISTADO_PLAZO_SECONDS
        for pagina in range(1, MAX_PAGES + 1):
            restante = limite - time.monotonic()
            if restante <= 0:
                raise ObrasSocialesTimeout("plazo del listado")
            params: dict = {"pagina": pagina, "por_pagina": por_pagina}
            if buscar:
                params["buscar"] = buscar
            response = self._enviar(
                "GET",
                "/obras-sociales",
                "listar",
                params=params,
                plazo=min(TIMEOUT_SECONDS, restante),
            )
            data = response.json()
            obras += [_obra_social(item) for item in data.get("datos", [])]
            if pagina >= int(data.get("total_paginas") or 1):
                break
        return obras

    def crear_solicitud(
        self, obra_social_id: str, paciente: str, fecha: str, estudio_id: int
    ) -> Solicitud:
        body = {
            "obra_social_id": str(obra_social_id),
            "paciente_nombre": paciente,
            "fecha": fecha,
            "referencia_externa": _referencia(estudio_id),
        }
        try:
            response = self._enviar("POST", "/solicitudes", "crear", json=body)
        except ObrasSocialesTimeout:
            # The request may exist: look for it by the reference of the study before failing.
            existente = self._buscar_por_referencia(_referencia(estudio_id))
            if existente is None:
                raise
            logger.warning("El alta de la solicitud venció por tiempo, pero ya existe.")
            return existente
        return _solicitud(response.json())

    def consultar_estado(self, solicitud_id: str) -> Solicitud:
        response = self._enviar("GET", f"/solicitudes/{solicitud_id}", "solicitud")
        return _solicitud(response.json())

    def autorizar(
        self, url: str, porcentaje: float | None = None, solicitud_id: str | None = None
    ) -> Solicitud:
        body = {} if porcentaje is None else {"porcentaje": porcentaje}
        return self._resolver(
            url, "autorizar", body, solicitud_id, lambda s: s.estado == AUTORIZADA
        )

    def rechazar(self, url: str, motivo: str, solicitud_id: str | None = None) -> Solicitud:
        return self._resolver(
            url, "rechazar", {"motivo": motivo}, solicitud_id, lambda s: s.estado == RECHAZADA
        )

    def cargar_demanda(self, solicitud_id: str, pdf: bytes) -> Solicitud:
        try:
            response = self._enviar(
                "POST",
                f"/solicitudes/{solicitud_id}/demanda",
                "demanda",
                files={"archivo": ("demanda.pdf", pdf, "application/pdf")},
            )
        except ObrasSocialesTimeout:
            actual = self.consultar_estado(solicitud_id)
            if actual.estado != DEMANDA_EN_CURSO:
                raise
            logger.warning("La demanda venció por tiempo, pero ya está en curso.")
            return actual
        return _solicitud(response.json())

    def autorizar_demanda(
        self, url: str, porcentaje: float | None, solicitud_id: str | None = None
    ) -> Solicitud:
        return self.autorizar(url, porcentaje, solicitud_id)

    def rechazar_demanda(self, url: str, motivo: str, solicitud_id: str | None = None) -> Solicitud:
        return self.rechazar(url, motivo, solicitud_id)

    # --- http ------------------------------------------------------------------------------

    def _resolver(
        self,
        url: str,
        accion: str,
        body: dict,
        solicitud_id: str | None,
        ya_aplicado: Callable[[Solicitud], bool],
    ) -> Solicitud:
        """Calls the URL of the request, rebuilt from our base URL and the token. Not repeated:
        after a timeout the request is looked up to see if the answer was already applied."""
        encontrado = _URL_DE_RESOLUCION.search(url or "")
        if encontrado is None or encontrado.group(2) != accion:
            raise ObrasSocialesError(
                "La solicitud no tiene guardada la dirección para resolverla.",
                "solicitud_sin_url",
                409,
            )
        path = f"/simulacion/{encontrado.group(1)}/{accion}"
        try:
            # The token is the credential here: this call does not carry the API key.
            response = self._enviar("POST", path, accion, json=body or None, con_clave=False)
        except ObrasSocialesTimeout:
            if solicitud_id is None:
                raise
            actual = self.consultar_estado(solicitud_id)
            if not ya_aplicado(actual):
                raise
            logger.warning("La resolución venció por tiempo, pero ya se aplicó.")
            return actual
        return _solicitud(response.json())

    def _buscar_por_referencia(self, referencia: str) -> Solicitud | None:
        response = self._enviar(
            "GET", "/solicitudes", "buscar", params={"buscar": referencia, "por_pagina": 100}
        )
        for item in response.json().get("datos", []):
            if item.get("referencia_externa") == referencia:
                return _solicitud(item)
        return None

    def _enviar(
        self,
        method: str,
        path: str,
        operacion: str,
        con_clave: bool = True,
        plazo: float = TIMEOUT_SECONDS,
        **kwargs,
    ) -> httpx.Response:
        response = self._request(method, path, con_clave, plazo, **kwargs)
        _revisar(response, operacion)
        return response

    def _request(
        self, method: str, path: str, con_clave: bool, plazo: float = TIMEOUT_SECONDS, **kwargs
    ) -> httpx.Response:
        settings = get_settings()
        if not (settings.obras_sociales_url and settings.obras_sociales_apikey):
            logger.warning(
                "El módulo de obras sociales no está configurado "
                "(OBRAS_SOCIALES_URL, OBRAS_SOCIALES_APIKEY)."
            )
            raise ObrasSocialesNoDisponible("sin configurar")
        headers = {"x-api-key": settings.obras_sociales_apikey} if con_clave else {}
        try:
            with httpx.Client(
                base_url=settings.obras_sociales_url.rstrip("/"),
                headers=headers,
                timeout=plazo,
                transport=self._transport,
            ) as client:
                return client.request(method, path, **kwargs)
        except httpx.HTTPError as error:
            # Only the kind of failure: the text of the exception could carry the headers.
            logger.warning(
                "No se pudo hablar con el módulo de obras sociales: %s.", type(error).__name__
            )
            if isinstance(error, httpx.TimeoutException):
                raise ObrasSocialesTimeout(type(error).__name__) from None
            raise ObrasSocialesNoDisponible(type(error).__name__) from None


def _referencia(estudio_id: int) -> str:
    return f"genlab-estudio-{estudio_id}"


def _obra_social(item: dict) -> ObraSocial:
    return ObraSocial(
        id=str(item["id"]),
        nombre=item["nombre"],
        porcentaje=float(item.get("porcentaje_cobertura") or 0),
        sigla=item.get("sigla"),
        rnos=item.get("rnos_codigo"),
    )


def _solicitud(item: dict) -> Solicitud:
    urls = item.get("urls_simulacion") or {}
    pct = item.get("porcentaje_cobertura")
    return Solicitud(
        id=str(item["id"]),
        estado=item["estado"],
        porcentaje=None if pct is None else float(pct),
        motivo_rechazo=item.get("motivo_rechazo"),
        demandas_presentadas=int(item.get("demandas_presentadas") or 0),
        url_autorizar=urls.get("autorizar"),
        url_rechazar=urls.get("rechazar"),
    )


def _revisar(response: httpx.Response, operacion: str) -> None:
    """Turns the status of the answer into a domain error. Never logs the key or the tokens."""
    status = response.status_code
    if status < 400:
        return
    error = _cuerpo_de_error(response)
    mensaje = error.get("mensaje") or ""
    if status == 400:
        campos = (error.get("detalle") or {}).get("campos") or []
        detalle = "; ".join(f"{c.get('campo')}: {c.get('problema')}" for c in campos)
        raise ObrasSocialesError(
            "El módulo de obras sociales no aceptó los datos"
            + (f" ({detalle})." if detalle else "."),
            "obra_social_datos_invalidos",
            422,
        )
    if status == 404:
        if operacion == "crear":
            raise ObrasSocialesError(
                "El módulo de obras sociales no conoce esa obra social.",
                "obra_social_inexistente",
                404,
            )
        raise ObrasSocialesError(
            "El módulo de obras sociales no conoce la solicitud.", "solicitud_inexistente", 404
        )
    if status == 409:
        actual = (error.get("detalle") or {}).get("estado_actual")
        if operacion == "demanda":
            if actual == DEMANDA_EN_CURSO:
                raise ObrasSocialesError(
                    "La solicitud ya tiene una demanda sin resolver.", "demanda_en_curso", 409
                )
            raise ObrasSocialesError(
                "Solo se puede presentar una demanda sobre una solicitud rechazada"
                + (f" (está {actual})." if actual else "."),
                "demanda_no_admitida",
                409,
            )
        raise ObrasSocialesError(
            "La obra social ya resolvió la solicitud"
            + (f" (está {actual}). Actualizá el estado." if actual else ". Actualizá el estado."),
            "solicitud_ya_resuelta",
            409,
        )
    if status == 413:
        raise ObrasSocialesError(
            "La demanda supera el tamaño máximo que acepta la obra social (5 MB).",
            "demanda_demasiado_grande",
            413,
        )
    # 401 (our key is wrong) is a problem of the platform, not of the user; 5xx is the module.
    logger.warning(
        "El módulo de obras sociales respondió %s en %s (%s).", status, operacion, mensaje[:80]
    )
    raise ObrasSocialesNoDisponible(f"http {status}")


def _cuerpo_de_error(response: httpx.Response) -> dict:
    try:
        error = response.json().get("error")
    except ValueError:
        return {}
    return error if isinstance(error, dict) else {}


def obtener_obras_sociales() -> ObrasSocialesIntegracion:
    if get_settings().integracion_obras_sociales == "real":
        return ObrasSocialesReal()
    return ObrasSocialesSimulador()
