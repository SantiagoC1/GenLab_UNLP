"""Adaptador del módulo externo MA3 (Cupones, Exoma Care API v2).

The real client talks to the Edge Function of the other group with the header `X-API-Key`. It
has no `Authorization` header and no group id: the key identifies the group. The key is a server
secret: it is never written in the code, in the logs or in an error message.

Contract (the platform keeps its own vocabulary, so the states are mapped):

  module           platform
  disponible       Vigente   (nobody holds it yet)
  medico           Vigente   (held by a doctor)
  paciente         Vigente   (given to a patient)
  usado            Usado
  (expired)        Vencido   (the module expires a coupon by itself after 30 days)

Errors of the module and what they become here (see `CuponesError`):

  400 invalid or expired  -> cupon_invalido_o_vencido
  403 another gerente     -> gerente_distinto
  404 unknown coupon      -> cupon_inexistente
  409 already used        -> cupon_ya_usado
  409 patient had one     -> paciente_con_cupon_previo (one per patient and group, even if used)
  401, 5xx, no network    -> CuponesNoDisponible (the platform answers 503, M10-RF3)

A write is never retried by itself: after a timeout the state of the coupon is asked first.
"""

import logging
from abc import ABC, abstractmethod
from collections.abc import Callable
from datetime import date, datetime
from zoneinfo import ZoneInfo

import httpx

from app.core.config import get_settings

logger = logging.getLogger("genlab.cupones")

TIMEOUT_SECONDS = 15.0
ARGENTINA_TIMEZONE = ZoneInfo("America/Argentina/Buenos_Aires")
PAGE_SIZE = 100
# A group does not hold more coupons than this: the search of one code stops here.
MAX_PAGES = 50
VIGENTE = "Vigente"
USADO = "Usado"
VENCIDO = "Vencido"
INEXISTENTE = "Inexistente"
# State of the module -> state of the platform.
ESTADOS_DEL_MODULO = {
    "disponible": VIGENTE,
    "medico": VIGENTE,
    "paciente": VIGENTE,
    "usado": USADO,
    "vencido": VENCIDO,
    "expirado": VENCIDO,
    "expired": VENCIDO,
}
# What the body of a 409 says when the patient already had a coupon, or when the coupon was used.
_PALABRAS_PREVIO = ("previo", "ya tuvo", "ya recib", "ya tiene", "already had", "previous")
_PALABRAS_USADO = ("usad", "used")

_ERRORES = {
    "cupon_invalido_o_vencido": (422, "El cupón no es válido o está vencido."),
    "gerente_distinto": (
        409,
        "El grupo ya tiene otro gerente médico en el módulo de cupones: solo él puede "
        "generar y asignar cupones.",
    ),
    "cupon_inexistente": (
        404,
        "El módulo de cupones no conoce ese cupón (o no es de este grupo).",
    ),
    "cupon_ya_usado": (409, "El cupón ya fue usado."),
    "paciente_con_cupon_previo": (
        409,
        "Ese paciente ya recibió un cupón: se permite uno por paciente, aunque ya lo haya usado.",
    ),
}


class CuponesError(Exception):
    """El módulo de cupones rechazó la solicitud (por ejemplo, un descuento inválido).

    `code` and `status_code` are what the platform answers to its own client.
    """

    def __init__(self, message: str, code: str = "cupones_rechazados", status_code: int = 502):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


class CuponesNoDisponible(Exception):
    """The module did not answer (network, timeout, 5xx) or refuses our key (401)."""


class CuponesTimeout(CuponesNoDisponible):
    """The request went out but the answer did not arrive: the write may have been applied."""


def _error(code: str) -> CuponesError:
    status_code, message = _ERRORES[code]
    return CuponesError(message, code=code, status_code=status_code)


class CuponesIntegracion(ABC):
    """Interfaz que usa el resto del sistema. El contrato real puede cambiar sin tocar a los demás."""

    @abstractmethod
    def obtener_cupones(
        self, descuento: int, cantidad: int, gerente_id: str | None = None
    ) -> list[dict]:
        """Devuelve: cupones nuevos con su estado. `gerente_id` es el usuario del gerente."""

    @abstractmethod
    def validar_cupon(self, codigo: str) -> dict:
        """Devuelve: cupón con estado (fecha y no uso)."""

    @abstractmethod
    def marcar_cupon_usado(self, codigo: str, paciente_id: str | None = None) -> dict:
        """Devuelve: cupón marcado como usado. `paciente_id` es quien lo canjea."""

    def asignar_cupon_a_medico(self, codigo: str, medico_id: str, gerente_id: str | None) -> None:
        """Avisa al módulo que el gerente le dio el cupón al médico (el simulador no lo necesita)."""
        return None

    def asignar_cupon_a_paciente(
        self, codigo: str, paciente_id: str, medico_id: str | None
    ) -> None:
        """Avisa al módulo que el médico le dio el cupón al paciente (el simulador no lo necesita)."""
        return None

    def recordar_cupones(self, cupones: list[dict]) -> None:
        """Le cuenta al módulo qué cupones guarda la plataforma (código, descuento y estado).

        El módulo real los conoce por su cuenta, así que no hace nada. Solo lo usa el simulador.
        """
        return None


# Cupones que emitió el simulador (el módulo real los guarda por su cuenta).
_EMITIDOS: dict[str, dict] = {}


def reiniciar_simulador() -> None:
    """Borra los cupones emitidos por el simulador. Lo usan los tests."""
    _EMITIDOS.clear()


def _numero(codigo: str) -> int:
    """El número de un código CUP-0007, o 0 si el código no tiene esa forma."""
    prefijo, _, numero = codigo.partition("-")
    return int(numero) if prefijo == "CUP" and numero.isdigit() else 0


class CuponesSimulador(CuponesIntegracion):
    """Emite, valida y marca cupones en memoria, para demostrar sin depender de otro grupo.

    Al reiniciar el backend olvida lo que emitió, pero la plataforma conserva los cupones en su
    base: por eso la plataforma se los recuerda con `recordar_cupones` antes de preguntarle.
    """

    def recordar_cupones(self, cupones: list[dict]) -> None:
        for cupon in cupones:
            _EMITIDOS.setdefault(
                cupon["codigo"],
                {
                    "codigo": cupon["codigo"],
                    "descuento": cupon["descuento"],
                    "estado": cupon["estado"],
                },
            )

    def obtener_cupones(
        self, descuento: int, cantidad: int, gerente_id: str | None = None
    ) -> list[dict]:
        if not 1 <= descuento <= 100:
            raise CuponesError("El descuento tiene que estar entre 1 y 100.")
        if not 1 <= cantidad <= 100:
            raise CuponesError("La cantidad tiene que estar entre 1 y 100.")
        nuevos = []
        for _ in range(cantidad):
            codigo = f"CUP-{max(map(_numero, _EMITIDOS), default=0) + 1:04d}"
            cupon = {"codigo": codigo, "descuento": descuento, "estado": "Vigente"}
            _EMITIDOS[codigo] = cupon
            nuevos.append(dict(cupon))
        return nuevos

    def validar_cupon(self, codigo: str) -> dict:
        cupon = _EMITIDOS.get(codigo)
        if cupon is None:
            return {"codigo": codigo, "descuento": 0, "estado": "Inexistente"}
        return dict(cupon)

    def marcar_cupon_usado(self, codigo: str, paciente_id: str | None = None) -> dict:
        cupon = _EMITIDOS.get(codigo)
        if cupon is None:
            raise CuponesError("El cupón no existe.")
        cupon["estado"] = "Usado"
        return dict(cupon)


class CuponesReal(CuponesIntegracion):
    """Cliente de la API de cupones del otro grupo (Exoma Care v2)."""

    def __init__(self, transport: httpx.BaseTransport | None = None):
        self._transport = transport

    # --- the operations --------------------------------------------------------------------

    def obtener_cupones(
        self, descuento: int, cantidad: int, gerente_id: str | None = None
    ) -> list[dict]:
        response = self._post(
            "/generar_cupones_gerencia",
            {
                "p_gerente_id": _gerente(gerente_id),
                "p_cantidad": cantidad,
                "p_porcentaje_descuento": descuento,
            },
        )

        try:
            items = _items(response.json())

            if len(items) != cantidad:
                raise ValueError("Unexpected number of generated coupons.")

            coupons = [_cupon(item, descuento, generated=True) for item in items]

            if len({coupon["codigo"] for coupon in coupons}) != cantidad:
                raise ValueError("Duplicate generated coupon codes.")

            return coupons

        except (KeyError, TypeError, ValueError, AttributeError):
            logger.warning("The coupons module returned an invalid generation response.")
            raise CuponesNoDisponible("invalid generation response") from None

    def validar_cupon(self, codigo: str) -> dict:
        encontrado = self._buscar(codigo)

        if encontrado is None:
            return {
                "codigo": codigo,
                "descuento": 0,
                "estado": INEXISTENTE,
            }

        try:
            return _cupon(encontrado, 0)
        except (KeyError, TypeError, ValueError, AttributeError):
            logger.warning("The coupons module returned an invalid coupon response.")
            raise CuponesNoDisponible("invalid coupon response") from None

    def marcar_cupon_usado(self, codigo: str, paciente_id: str | None = None) -> dict:
        if not paciente_id:
            raise CuponesError(
                "El cupón no está asignado a ningún paciente: no se puede canjear.",
                code="cupon_sin_paciente",
                status_code=409,
            )
        self._escribir(
            "/canjear_cupon",
            {"p_paciente_id": _id(paciente_id), "p_codigo": codigo},
            ya_aplicado=lambda c: _estado(c.get("estado")) == USADO,
        )
        return {"codigo": codigo, "descuento": 0, "estado": USADO}

    def asignar_cupon_a_medico(self, codigo: str, medico_id: str, gerente_id: str | None) -> None:
        self._escribir(
            "/asignar_cupon_a_medico",
            {
                "p_gerente_id": _gerente(gerente_id),
                "p_medico_id": _id(medico_id),
                "p_codigo": codigo,
            },
            ya_aplicado=lambda c: _id(c.get("medico_id")) == _id(medico_id),
        )

    def asignar_cupon_a_paciente(
        self, codigo: str, paciente_id: str, medico_id: str | None
    ) -> None:
        self._escribir(
            "/asignar_cupon_a_paciente",
            {"p_medico_id": _id(medico_id), "p_paciente_id": _id(paciente_id), "p_codigo": codigo},
            ya_aplicado=lambda c: _id(c.get("paciente_id")) == _id(paciente_id),
        )

    # --- http --------------------------------------------------------------------------------

    def _request(self, method: str, path: str, **kwargs) -> httpx.Response:
        settings = get_settings()
        if not (settings.cupones_url and settings.cupones_apikey):
            logger.warning(
                "El módulo de cupones no está configurado (CUPONES_URL, CUPONES_APIKEY)."
            )
            raise CuponesNoDisponible("sin configurar")
        try:
            with httpx.Client(
                base_url=settings.cupones_url.rstrip("/"),
                headers={"X-API-Key": settings.cupones_apikey},
                timeout=TIMEOUT_SECONDS,
                transport=self._transport,
            ) as client:
                return client.request(method, path, **kwargs)
        except httpx.HTTPError as error:
            # Only the kind of failure: the text of the exception could carry the headers.
            logger.warning("No se pudo hablar con el módulo de cupones: %s.", type(error).__name__)
            if isinstance(error, httpx.TimeoutException):
                raise CuponesTimeout(type(error).__name__) from None
            raise CuponesNoDisponible(type(error).__name__) from None

    def _post(self, path: str, body: dict) -> httpx.Response:
        response = self._request("POST", path, json=body)
        _revisar(response, path)
        return response

    def _escribir(self, path: str, body: dict, ya_aplicado: Callable[[dict], bool]) -> None:
        """A write is never sent twice. After a timeout the coupon is looked up: if it already has
        the effect that was asked for, the write counts as done; if not, or if nobody can tell,
        it fails as unavailable."""
        try:
            self._post(path, body)
        except CuponesTimeout:
            actual = self._buscar(body["p_codigo"])
            if actual is None or not ya_aplicado(actual):
                raise
            logger.warning("La escritura %s venció por tiempo, pero ya tuvo efecto.", path)

    def _buscar(self, codigo: str) -> dict | None:
        """The raw coupon with that code, looking page by page (the list has no code filter)."""
        offset = 0
        for _ in range(MAX_PAGES):
            response = self._request(
                "GET", "/cupones", params={"limit": PAGE_SIZE, "offset": offset}
            )
            _revisar(response, "/cupones")
            data = response.json()
            items = _items(data)
            for item in items:
                if str(item.get("codigo")) == codigo:
                    return item
            offset += PAGE_SIZE
            total = data.get("total") if isinstance(data, dict) else None
            if not items or total is None or offset >= total:
                return None
        return None


def _id(value) -> str | None:
    """Ids travel as strings."""
    return None if value is None else str(value)


def _gerente(gerente_id) -> str | None:
    """Devuelve el gerente que se le manda al módulo de cupones.

    El módulo registra un solo gerente por grupo y rechaza a cualquier
    otro. Si `CUPONES_GERENTE_ID` está definido se usa siempre ese, así
    cualquier gerente médico de la plataforma puede generar y asignar
    cupones. Si no, se manda el usuario que hace la acción.
    """
    return get_settings().cupones_gerente_id or _id(gerente_id)


def _items(data) -> list[dict]:
    """The coupons of an answer, whether the module sends a list or an object around it."""
    if isinstance(data, list):
        return data
    for key in ("items", "cupones", "data"):
        if isinstance(data.get(key), list):
            return data[key]
    return []


def _estado(valor) -> str:
    estado = ESTADOS_DEL_MODULO.get(str(valor).strip().lower())
    if estado is None:
        logger.warning("El módulo de cupones devolvió un estado desconocido: %r.", valor)
        raise CuponesNoDisponible("estado desconocido")
    return estado


def _is_coupon_expired(item: dict) -> bool:
    """Check the expiration date of an otherwise active coupon."""

    expiration = item.get("fecha_vencimiento")

    if expiration is None:
        return False

    try:
        expiration_date = date.fromisoformat(expiration)
    except (TypeError, ValueError):
        logger.warning("The coupons module returned an invalid expiration date.")
        raise CuponesNoDisponible("invalid expiration date") from None

    today = datetime.now(ARGENTINA_TIMEZONE).date()

    return expiration_date < today


def _cupon(
    item: dict,
    descuento: int,
    *,
    generated: bool = False,
) -> dict:
    """Normalize an external coupon into the platform's vocabulary."""

    code = item.get("codigo") or item.get("codigo_cupon")

    if not isinstance(code, str) or not code.strip():
        raise ValueError("Missing coupon code.")

    percentage = item.get("porcentaje_descuento")

    if percentage is None:
        percentage = item.get("porcentaje")

    if percentage is None:
        percentage = item.get("descuento")

    if percentage is None:
        percentage = descuento

    raw_state = item.get("estado")

    if raw_state is None and generated:
        raw_state = "disponible"

    state = _estado(raw_state)

    if state == VIGENTE and _is_coupon_expired(item):
        state = VENCIDO

    return {
        "codigo": code,
        "descuento": int(percentage),
        "estado": state,
    }


def _revisar(response: httpx.Response, path: str) -> None:
    """Turns the status of the answer into a domain error. Never logs the key."""
    status = response.status_code
    if status < 400:
        return
    if status == 400:
        raise _error("cupon_invalido_o_vencido")
    if status == 403:
        raise _error("gerente_distinto")
    if status == 404:
        raise _error("cupon_inexistente")
    if status == 409:
        # Two conflicts share the status. The body says which one; when it does not, the endpoint
        # does: giving a coupon to a patient fails because of the previous one.
        text = response.text.lower()
        previo = any(word in text for word in _PALABRAS_PREVIO)
        usado = any(word in text for word in _PALABRAS_USADO)
        if previo or (path.endswith("asignar_cupon_a_paciente") and not usado):
            raise _error("paciente_con_cupon_previo")
        raise _error("cupon_ya_usado")
    # 401 (our key is wrong) is a problem of the platform, not of the user; 5xx is the module.
    logger.warning("El módulo de cupones respondió %s en %s.", status, path)
    raise CuponesNoDisponible(f"http {status}")


def obtener_cupones() -> CuponesIntegracion:
    if get_settings().integracion_cupones == "real":
        return CuponesReal()
    return CuponesSimulador()
