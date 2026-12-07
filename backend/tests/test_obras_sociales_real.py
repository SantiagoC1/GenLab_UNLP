"""The real client of the obras sociales module (Grupo 9), against a simulated HTTP module.

No network, no real key. The client is the one of the application with a `MockTransport` under
it, so what is checked is what travels: the header, the bodies, the multipart, the host of the
calls and what each status becomes. The end-to-end tests run the real wiring (Supabase
repositories on the fake client) with that module behind.
"""

import json
import logging
import uuid
from types import SimpleNamespace

import httpx
import pytest

from app.core.enums import Rol
from app.integrations import obras_sociales as integracion
from app.integrations.avisos import obtener_avisos
from app.integrations.obras_sociales import (
    ObrasSocialesError,
    ObrasSocialesNoDisponible,
    ObrasSocialesReal,
    ObrasSocialesSimulador,
    ObrasSocialesTimeout,
    obtener_obras_sociales,
)
from app.main import app
from tests.fake_supabase import FakeSupabase
from tests.fakes import AvisosEspia
from unittest.mock import Mock

from app.integrations.avisos import AvisosSimulador

URL = "https://modulo.test/functions/v1/api"
KEY = "clave-secreta-de-prueba-0123456789"
OSDE = "3f6c1d52-6d0a-4a39-9a77-7c1b2f3e8a10"
SWISS = "8a2d9e44-1b0c-4c5e-8d7f-0a1b2c3d4e5f"
PDF = b"%PDF-1.4 demanda de prueba"
LUCIA = "lucia.fernandez@example.com"
ADMIN_ID = "u-admin"
PAY = "/presupuesto_pago"


def error(status: int, codigo: str, mensaje: str = "mensaje", **detalle) -> httpx.Response:
    return httpx.Response(
        status, json={"error": {"codigo": codigo, "mensaje": mensaje, "detalle": detalle}}
    )


class Modulo:
    """A tiny obras sociales module: it keeps the requests and answers like its OpenAPI says."""

    def __init__(self):
        self.obras = [
            {
                "id": OSDE,
                "rnos_codigo": "DEMO-001",
                "nombre": "OSDE",
                "sigla": "OSDE",
                "porcentaje_cobertura": 80,
            },
            {
                "id": SWISS,
                "rnos_codigo": "DEMO-002",
                "nombre": "Swiss Medical",
                "sigla": "SMG",
                "porcentaje_cobertura": 60,
            },
        ]
        self.solicitudes: dict[str, dict] = {}
        self.tokens: dict[str, str] = {}
        self.requests: list[httpx.Request] = []
        # path -> an answer or an exception, always
        self.respuestas: dict[str, httpx.Response | Exception] = {}

    def posts(self) -> list[httpx.Request]:
        return [r for r in self.requests if r.method == "POST"]

    def path(self, request: httpx.Request) -> str:
        return request.url.path.removeprefix("/functions/v1/api")

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = self.path(request)
        previsto = self.respuestas.get(path)
        if isinstance(previsto, Exception):
            raise previsto
        if previsto is not None:
            return previsto
        if path.startswith("/simulacion/"):
            return self._simulacion(request, path)
        if request.headers.get("x-api-key") != KEY:
            return error(401, "API_KEY_INVALIDA")
        if path == "/obras-sociales":
            return self._listar(request)
        if path == "/solicitudes" and request.method == "POST":
            return self._crear(json.loads(request.content))
        if path == "/solicitudes":
            buscar = request.url.params.get("buscar", "")
            datos = [s for s in self.solicitudes.values() if buscar in str(s["referencia_externa"])]
            return httpx.Response(200, json={"datos": datos, "total": len(datos)})
        partes = path.split("/")
        solicitud = self.solicitudes.get(partes[2]) if len(partes) > 2 else None
        if solicitud is None:
            return error(404, "NO_ENCONTRADO", "La solicitud no existe", recurso="solicitud")
        if len(partes) == 4 and partes[3] == "demanda":
            return self._demanda(request, solicitud)
        return httpx.Response(200, json=solicitud)

    def _listar(self, request) -> httpx.Response:
        params = request.url.params
        por_pagina = int(params.get("por_pagina", 20))
        if not 1 <= por_pagina <= 100:
            return error(400, "VALIDACION", campos=[{"campo": "por_pagina", "problema": "mal"}])
        pagina = int(params.get("pagina", 1))
        buscar = params.get("buscar", "").lower()
        obras = [o for o in self.obras if buscar in f"{o['nombre']} {o['sigla']}".lower()]
        inicio = (pagina - 1) * por_pagina
        return httpx.Response(
            200,
            json={
                "datos": obras[inicio : inicio + por_pagina],
                "pagina": pagina,
                "por_pagina": por_pagina,
                "total": len(obras),
                "total_paginas": max(1, -(-len(obras) // por_pagina)),
            },
        )

    def _crear(self, body: dict) -> httpx.Response:
        obra = next((o for o in self.obras if o["id"] == body.get("obra_social_id")), None)
        if len(body.get("paciente_nombre", "")) < 2:
            return error(400, "VALIDACION", campos=[{"campo": "paciente_nombre", "problema": "x"}])
        if obra is None:
            return error(404, "NO_ENCONTRADO", campo="obra_social_id")
        identificador, token = str(uuid.uuid4()), str(uuid.uuid4())
        host = "https://PROYECTO.supabase.co/functions/v1/api"  # the host of the examples
        self.solicitudes[identificador] = {
            "id": identificador,
            "estado": "pendiente",
            "obra_social": {"id": obra["id"], "nombre": obra["nombre"]},
            "paciente_nombre": body["paciente_nombre"],
            "fecha": body["fecha"],
            "referencia_externa": body.get("referencia_externa"),
            "porcentaje_cobertura": None,
            "motivo_rechazo": None,
            "demandas_presentadas": 0,
            "urls_simulacion": {
                "autorizar": f"{host}/simulacion/{token}/autorizar",
                "rechazar": f"{host}/simulacion/{token}/rechazar",
            },
        }
        self.tokens[token] = identificador
        return httpx.Response(201, json=self.solicitudes[identificador])

    def _simulacion(self, request, path: str) -> httpx.Response:
        _, _, token, accion = path.split("/")
        solicitud = self.solicitudes.get(self.tokens.get(token, ""))
        if solicitud is None:
            return error(404, "NO_ENCONTRADO", recurso="solicitud")
        if solicitud["estado"] not in ("pendiente", "demanda_en_curso"):
            return error(
                409,
                "ESTADO_INVALIDO",
                f"La solicitud ya fue {solicitud['estado']}",
                estado_actual=solicitud["estado"],
            )
        body = json.loads(request.content) if request.content else {}
        if accion == "autorizar":
            defecto = next(
                o["porcentaje_cobertura"]
                for o in self.obras
                if o["id"] == solicitud["obra_social"]["id"]
            )
            porcentaje = body.get("porcentaje", defecto)
            if not 0 <= porcentaje <= 100:
                return error(400, "VALIDACION", campos=[{"campo": "porcentaje", "problema": "x"}])
            solicitud.update(estado="autorizada", porcentaje_cobertura=porcentaje)
        else:
            if len(body.get("motivo", "")) < 3:
                return error(400, "VALIDACION", campos=[{"campo": "motivo", "problema": "x"}])
            solicitud.update(estado="rechazada", motivo_rechazo=body["motivo"])
        return httpx.Response(200, json=solicitud)

    def _demanda(self, request, solicitud: dict) -> httpx.Response:
        if solicitud["estado"] != "rechazada":
            return error(
                409,
                "ESTADO_INVALIDO",
                "Solo se puede presentar una demanda sobre una solicitud rechazada",
                estado_actual=solicitud["estado"],
            )
        solicitud["demandas_presentadas"] += 1
        solicitud["estado"] = "demanda_en_curso"
        return httpx.Response(201, json=solicitud)


@pytest.fixture
def modulo(monkeypatch) -> Modulo:
    settings = SimpleNamespace(
        obras_sociales_url=URL, obras_sociales_apikey=KEY, integracion_obras_sociales="real"
    )
    monkeypatch.setattr("app.integrations.obras_sociales.get_settings", lambda: settings)
    return Modulo()


@pytest.fixture
def cliente(modulo) -> ObrasSocialesReal:
    return ObrasSocialesReal(transport=httpx.MockTransport(modulo.handler))


def nueva(cliente, obra=OSDE, estudio=1):
    return cliente.crear_solicitud(obra, "Lucía Fernández", "2026-11-30", estudio)


# --- what travels ---------------------------------------------------------------------------


def test_the_key_goes_in_x_api_key_and_nowhere_else(cliente, modulo):
    cliente.listar_obras_sociales()
    solicitud = nueva(cliente)
    cliente.consultar_estado(solicitud.id)

    for request in modulo.requests:
        assert request.headers["x-api-key"] == KEY
        assert "authorization" not in request.headers
        assert KEY not in str(request.url) and KEY.encode() not in request.content


def test_the_resolution_calls_carry_no_key_the_token_is_the_credential(cliente, modulo):
    solicitud = nueva(cliente)

    cliente.autorizar(solicitud.url_autorizar, solicitud_id=solicitud.id)

    resolucion = modulo.posts()[-1]
    assert "x-api-key" not in resolucion.headers


def test_creating_sends_the_obra_social_id_the_patient_the_date_and_the_study(cliente, modulo):
    solicitud = nueva(cliente, estudio=7)

    (request,) = modulo.posts()
    assert request.url.path.endswith("/solicitudes")
    assert json.loads(request.content) == {
        "obra_social_id": OSDE,
        "paciente_nombre": "Lucía Fernández",
        "fecha": "2026-11-30",
        "referencia_externa": "genlab-estudio-7",
    }
    assert solicitud.estado == "pendiente"
    assert solicitud.url_autorizar.endswith("/autorizar")
    assert solicitud.url_rechazar.endswith("/rechazar")


def test_the_tokens_never_show_in_the_representation_of_a_request(cliente):
    solicitud = nueva(cliente)

    assert solicitud.url_autorizar.split("/")[-2] not in repr(solicitud)


def test_listing_asks_for_the_page_size_the_search_and_reads_every_page(cliente, modulo):
    modulo.obras += [
        {"id": f"id-{n}", "nombre": f"Obra {n}", "sigla": None, "porcentaje_cobertura": 50}
        for n in range(5)
    ]

    todas = cliente.listar_obras_sociales(por_pagina=3)

    assert len(todas) == 7
    pedidas = [r.url.params for r in modulo.requests]
    assert [(p["pagina"], p["por_pagina"]) for p in pedidas] == [("1", "3"), ("2", "3"), ("3", "3")]
    assert todas[0].id == OSDE and todas[0].porcentaje == 80 and todas[0].sigla == "OSDE"


def test_listing_can_search_by_name_and_the_page_size_stays_in_the_limits(cliente, modulo):
    (swiss,) = cliente.listar_obras_sociales(buscar="swiss")
    cliente.listar_obras_sociales(por_pagina=500)

    assert swiss.id == SWISS
    assert modulo.requests[0].url.params["buscar"] == "swiss"
    assert modulo.requests[1].url.params["por_pagina"] == "100"


# --- the host of the calls -------------------------------------------------------------------


def test_the_resolution_is_rebuilt_from_our_base_url_never_from_the_host_in_the_answer(
    cliente, modulo
):
    solicitud = nueva(cliente)
    assert "PROYECTO" in solicitud.url_autorizar

    cliente.autorizar(solicitud.url_autorizar, solicitud_id=solicitud.id)

    resolucion = modulo.posts()[-1]
    assert resolucion.url.host == "modulo.test"
    assert resolucion.url.path.startswith("/functions/v1/api/simulacion/")


@pytest.mark.parametrize(
    "url",
    [None, "", "https://x.test/otra/cosa", "https://x.test/simulacion/no-es-un-token/autorizar"],
)
def test_a_missing_or_strange_url_is_refused_before_any_call(cliente, modulo, url):
    with pytest.raises(ObrasSocialesError) as fallo:
        cliente.autorizar(url)

    assert fallo.value.code == "solicitud_sin_url"
    assert modulo.requests == []


def test_the_url_of_the_other_action_is_not_accepted(cliente, modulo):
    solicitud = nueva(cliente)

    with pytest.raises(ObrasSocialesError):
        cliente.autorizar(solicitud.url_rechazar)


# --- authorize, reject and the demanda -------------------------------------------------------


def test_authorizing_without_percentage_sends_no_body_and_the_module_uses_its_own(cliente, modulo):
    solicitud = nueva(cliente)

    autorizada = cliente.autorizar(solicitud.url_autorizar, solicitud_id=solicitud.id)

    assert modulo.posts()[-1].content == b""
    assert (autorizada.estado, autorizada.porcentaje) == ("autorizada", 80)


def test_authorizing_with_a_percentage_sends_it_and_it_replaces_the_default(cliente, modulo):
    solicitud = nueva(cliente)

    autorizada = cliente.autorizar(solicitud.url_autorizar, 62.5, solicitud.id)

    assert json.loads(modulo.posts()[-1].content) == {"porcentaje": 62.5}
    assert autorizada.porcentaje == 62.5


def test_rejecting_sends_the_motivo(cliente, modulo):
    solicitud = nueva(cliente)

    rechazada = cliente.rechazar(solicitud.url_rechazar, "No cubre el estudio", solicitud.id)

    assert json.loads(modulo.posts()[-1].content) == {"motivo": "No cubre el estudio"}
    assert (rechazada.estado, rechazada.motivo_rechazo) == ("rechazada", "No cubre el estudio")


def test_the_demanda_travels_as_multipart_in_the_field_archivo(cliente, modulo):
    solicitud = nueva(cliente)
    cliente.rechazar(solicitud.url_rechazar, "No cubre", solicitud.id)

    en_curso = cliente.cargar_demanda(solicitud.id, PDF)

    request = modulo.posts()[-1]
    assert request.url.path.endswith(f"/solicitudes/{solicitud.id}/demanda")
    assert request.headers["content-type"].startswith("multipart/form-data")
    assert b'name="archivo"' in request.content and PDF in request.content
    assert request.headers["x-api-key"] == KEY
    assert (en_curso.estado, en_curso.demandas_presentadas) == ("demanda_en_curso", 1)
    # the same two URLs resolve the demanda
    assert en_curso.url_autorizar == solicitud.url_autorizar


def test_the_demanda_is_authorized_with_its_own_percentage_and_can_be_rejected_and_repeated(
    cliente, modulo
):
    solicitud = nueva(cliente)
    cliente.rechazar(solicitud.url_rechazar, "No cubre", solicitud.id)
    cliente.cargar_demanda(solicitud.id, PDF)

    rechazada = cliente.rechazar_demanda(solicitud.url_rechazar, "Sigue sin cubrir", solicitud.id)
    assert rechazada.estado == "rechazada"
    cliente.cargar_demanda(solicitud.id, PDF)
    autorizada = cliente.autorizar_demanda(solicitud.url_autorizar, 100, solicitud.id)

    assert (autorizada.estado, autorizada.porcentaje) == ("autorizada", 100)
    assert modulo.solicitudes[solicitud.id]["demandas_presentadas"] == 2


def test_consulting_returns_the_state_the_percentage_and_the_motivo(cliente, modulo):
    solicitud = nueva(cliente)
    cliente.rechazar(solicitud.url_rechazar, "Motivo de prueba", solicitud.id)

    actual = cliente.consultar_estado(solicitud.id)

    assert (actual.estado, actual.motivo_rechazo, actual.porcentaje) == (
        "rechazada",
        "Motivo de prueba",
        None,
    )


# --- every status ---------------------------------------------------------------------------


def codigo_de(fallo) -> tuple:
    return fallo.value.code, fallo.value.status_code


def test_400_on_the_data_is_its_own_error_with_the_fields(cliente, modulo):
    with pytest.raises(ObrasSocialesError) as fallo:
        cliente.crear_solicitud(OSDE, "x", "2026-11-30", 1)

    assert codigo_de(fallo) == ("obra_social_datos_invalidos", 422)
    assert "paciente_nombre" in fallo.value.message


def test_400_on_the_listing_is_the_same_error(cliente, modulo):
    modulo.respuestas["/obras-sociales"] = error(400, "VALIDACION")

    with pytest.raises(ObrasSocialesError) as fallo:
        cliente.listar_obras_sociales()

    assert codigo_de(fallo) == ("obra_social_datos_invalidos", 422)


def test_404_creating_is_an_unknown_obra_social(cliente, modulo):
    with pytest.raises(ObrasSocialesError) as fallo:
        nueva(cliente, obra="no-existe")

    assert codigo_de(fallo) == ("obra_social_inexistente", 404)


@pytest.mark.parametrize(
    "operacion",
    [
        lambda c, s: c.consultar_estado("no-existe"),
        lambda c, s: c.cargar_demanda("no-existe", PDF),
        lambda c, s: c.autorizar(
            s.url_autorizar.replace(s.url_autorizar.split("/")[-2], str(uuid.uuid4()))
        ),
    ],
)
def test_404_elsewhere_is_an_unknown_request(cliente, modulo, operacion):
    solicitud = nueva(cliente)

    with pytest.raises(ObrasSocialesError) as fallo:
        operacion(cliente, solicitud)

    assert codigo_de(fallo) == ("solicitud_inexistente", 404)


def test_409_resolving_twice_is_an_already_resolved_request(cliente, modulo):
    solicitud = nueva(cliente)
    cliente.autorizar(solicitud.url_autorizar, solicitud_id=solicitud.id)

    for operacion in (
        lambda: cliente.autorizar(solicitud.url_autorizar),
        lambda: cliente.rechazar(solicitud.url_rechazar, "Tarde"),
    ):
        with pytest.raises(ObrasSocialesError) as fallo:
            operacion()
        assert codigo_de(fallo) == ("solicitud_ya_resuelta", 409)
        assert "autorizada" in fallo.value.message


def test_409_uploading_a_demanda_on_a_request_that_is_not_rejected(cliente, modulo):
    solicitud = nueva(cliente)

    with pytest.raises(ObrasSocialesError) as fallo:
        cliente.cargar_demanda(solicitud.id, PDF)

    assert codigo_de(fallo) == ("demanda_no_admitida", 409)


def test_409_uploading_a_second_demanda_while_one_is_unresolved(cliente, modulo):
    solicitud = nueva(cliente)
    cliente.rechazar(solicitud.url_rechazar, "No cubre", solicitud.id)
    cliente.cargar_demanda(solicitud.id, PDF)

    with pytest.raises(ObrasSocialesError) as fallo:
        cliente.cargar_demanda(solicitud.id, PDF)

    assert codigo_de(fallo) == ("demanda_en_curso", 409)


def test_413_is_a_demanda_that_is_too_big(cliente, modulo):
    solicitud = nueva(cliente)
    modulo.respuestas[f"/solicitudes/{solicitud.id}/demanda"] = error(
        413, "ARCHIVO_DEMASIADO_GRANDE", max_bytes=5242880
    )

    with pytest.raises(ObrasSocialesError) as fallo:
        cliente.cargar_demanda(solicitud.id, PDF)

    assert codigo_de(fallo) == ("demanda_demasiado_grande", 413)


def test_400_uploading_something_that_is_not_a_pdf(cliente, modulo):
    solicitud = nueva(cliente)
    modulo.respuestas[f"/solicitudes/{solicitud.id}/demanda"] = error(
        400, "VALIDACION", campos=[{"campo": "archivo", "problema": "no es un PDF"}]
    )

    with pytest.raises(ObrasSocialesError) as fallo:
        cliente.cargar_demanda(solicitud.id, b"no es un pdf")

    assert codigo_de(fallo) == ("obra_social_datos_invalidos", 422)
    assert "archivo" in fallo.value.message


OPERACIONES = {
    "listar": ("/obras-sociales", lambda c, s: c.listar_obras_sociales()),
    "crear": ("/solicitudes", lambda c, s: nueva(c)),
    "consultar": ("/solicitudes/{id}", lambda c, s: c.consultar_estado(s.id)),
    "demanda": ("/solicitudes/{id}/demanda", lambda c, s: c.cargar_demanda(s.id, PDF)),
    "autorizar": (
        "/simulacion/{token}/autorizar",
        lambda c, s: c.autorizar(s.url_autorizar),
    ),
    "rechazar": (
        "/simulacion/{token}/rechazar",
        lambda c, s: c.rechazar(s.url_rechazar, "Motivo"),
    ),
}


@pytest.mark.parametrize("operacion", OPERACIONES)
@pytest.mark.parametrize("status", [401, 500, 502, 503])
def test_a_bad_key_or_a_failing_module_is_unavailable_and_leaks_nothing(
    cliente, modulo, operacion, status, caplog
):
    solicitud = nueva(cliente)
    path, llamar = OPERACIONES[operacion]
    token = solicitud.url_autorizar.split("/")[-2]
    modulo.respuestas[path.format(id=solicitud.id, token=token)] = httpx.Response(status, text=KEY)

    with caplog.at_level(logging.DEBUG), pytest.raises(ObrasSocialesNoDisponible) as fallo:
        llamar(cliente, solicitud)

    assert KEY not in caplog.text and KEY not in str(fallo.value)
    assert token not in caplog.text


@pytest.mark.parametrize("fallo", [httpx.ConnectError("sin red " + KEY), httpx.ReadError("corte")])
def test_no_network_is_unavailable_and_the_error_text_does_not_leak(cliente, modulo, fallo, caplog):
    modulo.respuestas["/obras-sociales"] = fallo

    with caplog.at_level(logging.DEBUG), pytest.raises(ObrasSocialesNoDisponible) as error_:
        cliente.listar_obras_sociales()

    assert KEY not in caplog.text and KEY not in str(error_.value)


def test_without_url_or_key_it_is_unavailable_and_nothing_is_sent(monkeypatch, modulo):
    vacia = SimpleNamespace(
        obras_sociales_url="", obras_sociales_apikey="", integracion_obras_sociales="real"
    )
    monkeypatch.setattr("app.integrations.obras_sociales.get_settings", lambda: vacia)

    with pytest.raises(ObrasSocialesNoDisponible):
        ObrasSocialesReal(transport=httpx.MockTransport(modulo.handler)).listar_obras_sociales()

    assert modulo.requests == []


# --- timeouts: a write is never repeated -----------------------------------------------------


def test_a_timeout_creating_looks_the_request_up_by_the_reference_before_failing(cliente, modulo):
    existente = nueva(cliente, estudio=4)
    modulo.respuestas["/solicitudes"] = httpx.ReadTimeout("lento")
    # the module did create it: the search finds it (the answer is only for the POST)
    original = modulo.handler

    def con_busqueda(request):
        if request.method == "GET" and modulo.path(request) == "/solicitudes":
            modulo.respuestas.pop("/solicitudes")
        return original(request)

    cliente = ObrasSocialesReal(transport=httpx.MockTransport(con_busqueda))

    solicitud = cliente.crear_solicitud(OSDE, "Lucía Fernández", "2026-11-30", 4)

    assert solicitud.id == existente.id
    assert len([r for r in modulo.posts() if r.url.path.endswith("/solicitudes")]) == 2


def test_a_timeout_creating_that_left_nothing_fails_and_is_not_repeated(cliente, modulo):
    original = modulo.handler

    def lento(request):
        if request.method == "POST":
            raise httpx.ReadTimeout("lento")
        return original(request)

    cliente = ObrasSocialesReal(transport=httpx.MockTransport(lento))

    with pytest.raises(ObrasSocialesTimeout):
        cliente.crear_solicitud(OSDE, "Lucía Fernández", "2026-11-30", 4)

    assert [r.method for r in modulo.requests].count("POST") == 0  # the module never saw it
    assert modulo.solicitudes == {}


def test_a_timeout_resolving_that_was_applied_counts_as_done_without_sending_it_again(
    cliente, modulo
):
    solicitud = nueva(cliente)
    resolver = modulo.respuestas
    original = modulo.handler
    enviadas = []

    def aplica_y_vence(request):
        if request.method == "POST" and "/simulacion/" in request.url.path:
            enviadas.append(request)
            original(request)  # the module applies it...
            raise httpx.ReadTimeout("lento")  # ...but the answer is lost
        return original(request)

    cliente = ObrasSocialesReal(transport=httpx.MockTransport(aplica_y_vence))

    autorizada = cliente.autorizar(solicitud.url_autorizar, 70, solicitud.id)

    assert autorizada.estado == "autorizada" and autorizada.porcentaje == 70
    assert len(enviadas) == 1
    assert resolver == {}


def test_a_timeout_resolving_that_was_not_applied_fails_and_is_not_repeated(cliente, modulo):
    solicitud = nueva(cliente)
    original = modulo.handler
    enviadas = []

    def vence(request):
        if request.method == "POST" and "/simulacion/" in request.url.path:
            enviadas.append(request)
            raise httpx.ConnectTimeout("lento")
        return original(request)

    cliente = ObrasSocialesReal(transport=httpx.MockTransport(vence))

    with pytest.raises(ObrasSocialesTimeout):
        cliente.rechazar(solicitud.url_rechazar, "Motivo", solicitud.id)

    assert len(enviadas) == 1
    assert modulo.solicitudes[solicitud.id]["estado"] == "pendiente"


def test_a_timeout_uploading_a_demanda_checks_that_it_is_in_course(cliente, modulo):
    solicitud = nueva(cliente)
    cliente.rechazar(solicitud.url_rechazar, "No cubre", solicitud.id)
    original = modulo.handler
    enviadas = []

    def aplica_y_vence(request):
        if request.method == "POST" and request.url.path.endswith("/demanda"):
            enviadas.append(request)
            original(request)
            raise httpx.ReadTimeout("lento")
        return original(request)

    cliente = ObrasSocialesReal(transport=httpx.MockTransport(aplica_y_vence))

    assert cliente.cargar_demanda(solicitud.id, PDF).estado == "demanda_en_curso"
    assert len(enviadas) == 1


def test_if_the_check_after_a_timeout_also_fails_it_is_unavailable(cliente, modulo):
    solicitud = nueva(cliente)
    original = modulo.handler

    def todo_cae(request):
        if request.method == "POST" and "/simulacion/" in request.url.path:
            raise httpx.ReadTimeout("lento")
        if request.method == "GET":
            return httpx.Response(503)
        return original(request)

    cliente = ObrasSocialesReal(transport=httpx.MockTransport(todo_cae))

    with pytest.raises(ObrasSocialesNoDisponible):
        cliente.autorizar(solicitud.url_autorizar, solicitud_id=solicitud.id)


# --- the switch and the simulator -----------------------------------------------------------


def test_the_mode_decides_the_client(monkeypatch):
    for modo, clase in (("real", ObrasSocialesReal), ("simulador", ObrasSocialesSimulador)):
        monkeypatch.setattr(
            "app.integrations.obras_sociales.get_settings",
            lambda modo=modo: SimpleNamespace(integracion_obras_sociales=modo),
        )
        assert isinstance(obtener_obras_sociales(), clase)


@pytest.fixture
def simulador():
    integracion.reiniciar_simulador()
    yield ObrasSocialesSimulador()
    integracion.reiniciar_simulador()


def test_the_simulator_lists_a_few_obras_sociales_with_different_percentages(simulador):
    obras = simulador.listar_obras_sociales()

    assert obras[0].nombre == "Obra social de ejemplo" and obras[0].porcentaje == 70
    assert len({o.porcentaje for o in obras}) >= 3
    assert len({o.id for o in obras}) == len(obras)
    assert [o.nombre for o in simulador.listar_obras_sociales(buscar="swiss")] == ["Swiss Medical"]
    assert len(simulador.listar_obras_sociales(por_pagina=2)) == 2


def test_the_simulator_keeps_the_life_of_a_request(simulador):
    osde = next(o for o in simulador.listar_obras_sociales() if o.nombre == "OSDE")

    solicitud = simulador.crear_solicitud(osde.id, "Lucía", "2026-11-30", 1)
    assert solicitud.estado == "pendiente" and solicitud.url_autorizar and solicitud.url_rechazar

    rechazada = simulador.rechazar(solicitud.url_rechazar, "No cubre", solicitud.id)
    assert (rechazada.estado, rechazada.motivo_rechazo) == ("rechazada", "No cubre")
    with pytest.raises(ObrasSocialesError) as fallo:
        simulador.autorizar(solicitud.url_autorizar, solicitud_id=solicitud.id)
    assert fallo.value.code == "solicitud_ya_resuelta"

    assert simulador.cargar_demanda(solicitud.id, PDF).estado == "demanda_en_curso"
    with pytest.raises(ObrasSocialesError) as fallo:
        simulador.cargar_demanda(solicitud.id, PDF)
    assert fallo.value.code == "demanda_en_curso"

    autorizada = simulador.autorizar_demanda(solicitud.url_autorizar, 55, solicitud.id)
    assert (autorizada.estado, autorizada.porcentaje) == ("autorizada", 55)
    assert simulador.consultar_estado(solicitud.id).estado == "autorizada"


def test_the_simulator_authorizes_with_the_percentage_of_the_obra_social_by_default(simulador):
    swiss = next(o for o in simulador.listar_obras_sociales() if o.nombre == "Swiss Medical")
    solicitud = simulador.crear_solicitud(swiss.id, "Lucía", "2026-11-30", 1)

    assert simulador.autorizar(solicitud.url_autorizar, solicitud_id=solicitud.id).porcentaje == 60


def test_the_simulator_refuses_an_unknown_obra_social_and_forgets_nothing_it_cannot(simulador):
    with pytest.raises(ObrasSocialesError) as fallo:
        simulador.crear_solicitud("no-existe", "Lucía", "2026-11-30", 1)
    assert fallo.value.code == "obra_social_inexistente"
    # after a restart the platform still has the id and the URLs: a request it does not know is pendiente
    assert simulador.consultar_estado("OS-9999").estado == "pendiente"


# --- end to end on the real wiring -----------------------------------------------------------


@pytest.fixture
def db(monkeypatch, modulo):
    fake = FakeSupabase(
        users=[
            {
                "id": ADMIN_ID,
                "email": "admin@example.com",
                "role": Rol.ADMINISTRATIVO_LABORATORIO,
                "blocked": False,
            },
            {
                "id": "u-doctor",
                "email": "ana.perez@example.com",
                "role": Rol.MEDICO_TRATANTE,
                "blocked": False,
            },
            {
                "id": "u-lucia",
                "email": LUCIA,
                "role": Rol.PACIENTE,
                "blocked": False,
            },
        ],
        notifications=[],
        notification_deliveries=[],
        patients=[
            {
                "id": "p-lucia",
                "account_user_id": "u-lucia",
                "first_name": "Lucía",
                "last_name": "Fernández",
                "dni": "30111222",
            }
        ],
        studies=[{"id": 1, "patient_id": "p-lucia", "requested_by": "u-doctor", "state": "Creado"}],
        study_genes=[{"study_id": 1, "gene": g} for g in ("GBA", "GLA", "IDUA")],
        study_state_history=[
            {"study_id": 1, "from_state": None, "to_state": "Creado", "changed_by": "u-doctor"}
        ],
        budgets=[
            {
                "study_id": 1,
                "gene_count": 3,
                "amount_usd": 500,
                "issued_by": ADMIN_ID,
                "applied_coupon_code": None,
                "applied_coupon_pct": None,
            }
        ],
    )
    monkeypatch.setattr("app.core.dev_auth.is_enabled", lambda: False)
    monkeypatch.setattr("app.core.supabase_tables.supabase_admin", fake)
    monkeypatch.setattr("app.modules.consulta_medica.repository.supabase_admin", fake)
    app.dependency_overrides[obtener_obras_sociales] = lambda: ObrasSocialesReal(
        transport=httpx.MockTransport(modulo.handler)
    )
    app.dependency_overrides[obtener_avisos] = lambda: AvisosEspia()
    return fake


def como_paciente(login_as):
    login_as(Rol.PACIENTE, id="u-lucia", email=LUCIA)


def como_administrativo(login_as):
    login_as(Rol.ADMINISTRATIVO_LABORATORIO, id=ADMIN_ID, email="admin@example.com")


def elegir(client, login_as, **cuerpo):
    como_paciente(login_as)
    return client.post(f"{PAY}/mis-estudios/1/cobertura", json=cuerpo or {"obra_social_id": OSDE})


def responder(client, login_as, **cuerpo):
    como_administrativo(login_as)
    return client.post(f"{PAY}/estudios/1/autorizacion", json=cuerpo)


def cobertura(db) -> dict:
    return db.rows("authorizations")[0]


def test_choosing_by_id_creates_the_request_and_stores_the_ids_and_the_urls(
    client, login_as, db, modulo
):
    como_paciente(login_as)
    obras = client.get(f"{PAY}/obras-sociales").json()
    assert obras == [
        {"id": OSDE, "nombre": "OSDE", "cobertura": 80},
        {"id": SWISS, "nombre": "Swiss Medical", "cobertura": 60},
    ]

    r = elegir(client, login_as, obra_social_id=SWISS)

    assert r.status_code == 201, r.text
    fila = cobertura(db)
    assert (fila["insurance_id"], fila["insurance_name"], fila["coverage_pct"]) == (
        SWISS,
        "Swiss Medical",
        60,
    )
    (solicitud_id,) = modulo.solicitudes
    assert fila["external_id"] == solicitud_id
    assert "/simulacion/" in fila["authorize_url"] and "/simulacion/" in fila["reject_url"]
    assert json.loads(modulo.posts()[0].content)["referencia_externa"] == "genlab-estudio-1"
    assert json.loads(modulo.posts()[0].content)["paciente_nombre"] == "Lucía Fernández"


def test_the_urls_and_tokens_never_reach_the_answers_of_the_api(client, login_as, db, modulo):
    r = elegir(client, login_as)
    token = next(iter(modulo.tokens))

    textos = [
        r.text,
        client.get(f"{PAY}/mis-estudios").text,
        client.get(f"{PAY}/obras-sociales").text,
    ]
    como_administrativo(login_as)
    textos += [client.get(f"{PAY}/autorizaciones-pendientes").text]
    textos += [responder(client, login_as, resultado="Autorizado").text]

    assert all(token not in t and "simulacion" not in t for t in textos)


def test_the_name_still_works_when_the_screen_does_not_send_the_id(client, login_as, db, modulo):
    r = elegir(client, login_as, obra_social="Swiss Medical")

    assert r.status_code == 201
    assert cobertura(db)["insurance_id"] == SWISS


def test_the_id_wins_over_the_name(client, login_as, db, modulo):
    elegir(client, login_as, obra_social_id=SWISS, obra_social="OSDE")

    assert cobertura(db)["insurance_name"] == "Swiss Medical"


def test_an_id_the_module_does_not_list_is_not_chosen_by_its_name_either(
    client, login_as, db, modulo
):
    r = elegir(client, login_as, obra_social_id="no-existe", obra_social="OSDE")

    assert r.status_code == 409 and r.json()["code"] == "obra_social_no_listada"
    assert db.rows("authorizations") == [] and modulo.solicitudes == {}


def test_a_request_without_obra_social_is_invalid(client, login_as, db, modulo):
    assert elegir(client, login_as, otra="cosa").status_code == 422


def test_authorizing_calls_the_url_and_saves_the_percentage_the_module_answers(
    client, login_as, db, modulo
):
    elegir(client, login_as)

    r = responder(client, login_as, resultado="Autorizado")

    assert r.status_code == 200, r.text
    assert (r.json()["estado"], r.json()["porcentaje"]) == ("Autorizado", 80)
    resolucion = modulo.posts()[-1]
    assert resolucion.url.path.endswith("/autorizar") and resolucion.content == b""
    assert resolucion.url.host == "modulo.test"
    assert (cobertura(db)["status"], cobertura(db)["coverage_pct"]) == ("Autorizado", 80)
    assert db.rows("studies")[0]["state"] == "Autorizado"
    assert db.rows("study_state_history")[-1]["changed_by"] == ADMIN_ID
    assert db.rows("payments")[0]["method"] == "obra_social (OSDE)"


def test_rejecting_sends_the_motivo_to_the_module_and_then_saves_it(client, login_as, db, modulo):
    elegir(client, login_as)

    r = responder(client, login_as, resultado="Rechazado", motivo="No cubre el estudio")

    assert r.status_code == 200, r.text
    resolucion = modulo.posts()[-1]
    assert resolucion.url.path.endswith("/rechazar")
    assert json.loads(resolucion.content) == {"motivo": "No cubre el estudio"}
    assert cobertura(db)["rejection_reason"] == "No cubre el estudio"
    assert db.rows("studies")[0]["state"] == "Rechazado"


def test_a_motivo_of_two_characters_is_refused_before_asking_the_module(
    client, login_as, db, modulo
):
    elegir(client, login_as)
    antes = len(modulo.requests)

    r = responder(client, login_as, resultado="Rechazado", motivo="no")

    assert r.status_code == 422 and len(modulo.requests) == antes


def test_if_the_module_is_down_nothing_is_saved_and_it_is_503(client, login_as, db, modulo):
    elegir(client, login_as)
    token = next(iter(modulo.tokens))
    modulo.respuestas[f"/simulacion/{token}/autorizar"] = httpx.Response(503)

    r = responder(client, login_as, resultado="Autorizado")

    assert r.status_code == 503
    assert db.rows("studies")[0]["state"] == "Creado" and cobertura(db)["status"] == "Pendiente"


def test_if_the_module_already_resolved_it_the_answer_says_to_refresh(client, login_as, db, modulo):
    elegir(client, login_as)
    solicitud = next(iter(modulo.solicitudes.values()))
    solicitud["estado"] = "autorizada"

    r = responder(client, login_as, resultado="Autorizado")

    assert r.status_code == 409 and r.json()["code"] == "solicitud_ya_resuelta"
    assert db.rows("studies")[0]["state"] == "Creado"


def test_refreshing_records_an_authorization_the_obra_social_already_gave(
    client, login_as, db, modulo
):
    elegir(client, login_as)
    solicitud = next(iter(modulo.solicitudes.values()))
    solicitud.update(estado="autorizada", porcentaje_cobertura=72)
    como_administrativo(login_as)

    r = client.post(f"{PAY}/estudios/1/autorizacion/actualizar-estado")

    assert r.status_code == 200, r.text
    assert r.json() == {
        "estudio_id": 1,
        "estado_estudio": "Autorizado",
        "estado_solicitud": "autorizada",
        "porcentaje": 72,
        "motivo_rechazo": None,
        "demandas_presentadas": 0,
        "actualizado": True,
    }
    assert cobertura(db)["coverage_pct"] == 72
    assert db.rows("payments")[0]["method"] == "obra_social (OSDE)"
    assert db.rows("study_state_history")[-1]["changed_by"] == ADMIN_ID


def test_refreshing_records_a_rejection_with_the_motivo_of_the_module(client, login_as, db, modulo):
    elegir(client, login_as)
    next(iter(modulo.solicitudes.values())).update(estado="rechazada", motivo_rechazo="Falta orden")
    como_administrativo(login_as)

    r = client.post(f"{PAY}/estudios/1/autorizacion/actualizar-estado")

    assert r.json()["estado_estudio"] == "Rechazado" and r.json()["actualizado"] is True
    assert cobertura(db)["rejection_reason"] == "Falta orden"


def test_refreshing_a_request_still_pending_changes_nothing(client, login_as, db, modulo):
    elegir(client, login_as)
    como_administrativo(login_as)

    r = client.post(f"{PAY}/estudios/1/autorizacion/actualizar-estado")

    assert r.status_code == 200
    assert (r.json()["estado_solicitud"], r.json()["actualizado"]) == ("pendiente", False)
    assert db.rows("studies")[0]["state"] == "Creado"
    # reading only: nothing was written to the module
    assert [r.method for r in modulo.requests[-1:]] == ["GET"]


def test_refreshing_a_study_without_a_request_or_unknown_or_without_role(
    client, login_as, db, modulo
):
    como_administrativo(login_as)
    sin_solicitud = client.post(f"{PAY}/estudios/1/autorizacion/actualizar-estado")
    desconocido = client.post(f"{PAY}/estudios/99/autorizacion/actualizar-estado")
    como_paciente(login_as)
    prohibido = client.post(f"{PAY}/estudios/1/autorizacion/actualizar-estado")

    assert (sin_solicitud.status_code, sin_solicitud.json()["code"]) == (409, "sin_solicitud")
    assert desconocido.status_code == 404
    assert prohibido.status_code == 403


def test_refreshing_when_the_module_is_down_is_503(client, login_as, db, modulo):
    elegir(client, login_as)
    modulo.respuestas[f"/solicitudes/{next(iter(modulo.solicitudes))}"] = httpx.Response(500)
    como_administrativo(login_as)

    assert client.post(f"{PAY}/estudios/1/autorizacion/actualizar-estado").status_code == 503


def rechazar_y_adjuntar_demanda(client, login_as):
    elegir(client, login_as)
    assert (
        responder(client, login_as, resultado="Rechazado", motivo="No cubre el estudio").status_code
        == 200
    )
    como_paciente(login_as)
    return client.post(
        f"{PAY}/mis-estudios/1/demanda",
        content=PDF,
        headers={"Content-Type": "application/pdf", "X-Nombre-Archivo": "demanda.pdf"},
    )


def test_the_demanda_is_uploaded_to_the_module_and_stored_here(client, login_as, db, modulo):
    r = rechazar_y_adjuntar_demanda(client, login_as)

    assert r.status_code == 201, r.text
    (solicitud,) = modulo.solicitudes.values()
    assert solicitud["estado"] == "demanda_en_curso" and solicitud["demandas_presentadas"] == 1
    assert b'name="archivo"' in modulo.posts()[-1].content
    assert cobertura(db)["demand_name"] == "demanda.pdf"


def test_authorizing_the_demanda_uses_the_percentage_given_not_the_default(
    client, login_as, db, modulo
):
    rechazar_y_adjuntar_demanda(client, login_as)

    r = responder(client, login_as, resultado="Autorizado", porcentaje=100)

    assert r.status_code == 200, r.text
    assert json.loads(modulo.posts()[-1].content) == {"porcentaje": 100}
    assert r.json()["porcentaje"] == 100
    assert cobertura(db)["coverage_pct"] == 100 and cobertura(db)["status"] == "Autorizado"
    assert db.rows("studies")[0]["state"] == "Autorizado"


def test_authorizing_the_demanda_without_a_percentage_saves_what_the_module_answers(
    client, login_as, db, modulo
):
    rechazar_y_adjuntar_demanda(client, login_as)

    r = responder(client, login_as, resultado="Autorizado")

    assert r.json()["porcentaje"] == 80  # the default of the obra social, as the module said it
    assert modulo.posts()[-1].content == b""


def test_rejecting_the_demanda_allows_another_one(client, login_as, db, modulo):
    rechazar_y_adjuntar_demanda(client, login_as)

    r = responder(client, login_as, resultado="Rechazado", motivo="Sigue sin cubrirlo")
    como_paciente(login_as)
    otra = client.post(
        f"{PAY}/mis-estudios/1/demanda", content=PDF, headers={"Content-Type": "application/pdf"}
    )

    assert r.status_code == 200 and otra.status_code == 201, otra.text
    assert next(iter(modulo.solicitudes.values()))["demandas_presentadas"] == 2


def test_a_percentage_out_of_range_or_with_many_decimals_is_refused(client, login_as, db, modulo):
    elegir(client, login_as)

    for porcentaje in (-1, 100.01, 50.123):
        r = responder(client, login_as, resultado="Autorizado", porcentaje=porcentaje)
        assert r.status_code == 422, porcentaje
    assert db.rows("studies")[0]["state"] == "Creado"


def test_the_module_refusing_the_demanda_stores_nothing_here(client, login_as, db, modulo):
    elegir(client, login_as)
    responder(client, login_as, resultado="Rechazado", motivo="No cubre el estudio")
    solicitud = next(iter(modulo.solicitudes.values()))
    modulo.respuestas[f"/solicitudes/{solicitud['id']}/demanda"] = error(
        409, "ESTADO_INVALIDO", estado_actual="demanda_en_curso"
    )
    como_paciente(login_as)

    r = client.post(
        f"{PAY}/mis-estudios/1/demanda", content=PDF, headers={"Content-Type": "application/pdf"}
    )

    assert r.status_code == 409 and r.json()["code"] == "demanda_en_curso"
    assert cobertura(db)["demand_name"] is None


def test_a_coverage_stored_before_the_module_kept_its_urls_is_answered_here_only(
    client, login_as, db, modulo
):
    elegir(client, login_as)
    fila = cobertura(db)
    fila["authorize_url"] = fila["reject_url"] = None
    antes = len(modulo.requests)

    r = responder(client, login_as, resultado="Autorizado")

    assert r.status_code == 200 and len(modulo.requests) == antes
    assert db.rows("studies")[0]["state"] == "Autorizado"


def test_the_libraries_that_log_every_address_never_show_the_token(caplog):
    token = str(uuid.uuid4())
    with caplog.at_level(logging.DEBUG):
        logging.getLogger("httpx").info(
            'HTTP Request: %s %s "%s"',
            "POST",
            f"https://modulo.test/functions/v1/api/simulacion/{token}/autorizar",
            "HTTP/1.1 200 OK",
        )
        logging.getLogger("httpcore.http11").debug(
            "send_request %s", f"/simulacion/{token}/rechazar"
        )

    assert token not in caplog.text
    assert "/simulacion/<token>/autorizar" in caplog.text


# --- Persistent authorization notifications ---------------------------------


@pytest.fixture
def persistent_coverage_notifications(db):
    integration = AvisosSimulador()

    app.dependency_overrides[obtener_avisos] = lambda: integration

    return integration


def assert_persisted_coverage_notification(db):
    notifications = db.rows("notifications")
    deliveries = db.rows("notification_deliveries")

    assert len(notifications) == 1
    assert len(deliveries) == 1

    notification = notifications[0]
    delivery = deliveries[0]

    assert notification["user_id"] == "u-lucia"
    assert notification["study_id"] == 1
    assert notification["is_read"] is False

    assert delivery["notification_id"] == notification["id"]
    assert delivery["recipient_email"] == LUCIA
    assert delivery["external_notice_id"] is not None
    assert delivery["status"] == "pendiente"

    assert delivery["idempotency_key"].startswith(
        "genlab-authorization-1-"
    )

    assert delivery["idempotency_key"].endswith("-u-lucia")

    return notification, delivery


def assert_no_coverage_notifications(db):
    assert db.rows("notifications") == []
    assert db.rows("notification_deliveries") == []


def test_manual_approval_persists_notifications(
    client,
    login_as,
    db,
    modulo,
    persistent_coverage_notifications,
):
    selected = elegir(client, login_as)

    assert selected.status_code == 201

    assert_no_coverage_notifications(db)

    response = responder(
        client,
        login_as,
        resultado="Autorizado",
    )

    assert response.status_code == 200, response.text
    assert response.json()["paciente_avisado"] is True

    assert db.rows("studies")[0]["state"] == "Autorizado"
    assert cobertura(db)["status"] == "Autorizado"
    assert cobertura(db)["coverage_pct"] == 80

    assert len(db.rows("payments")) == 1

    notification, _ = assert_persisted_coverage_notification(db)

    assert "autorizó" in notification["message"]
    assert "turno" in notification["message"]


def test_manual_rejection_persists_notifications(
    client,
    login_as,
    db,
    modulo,
    persistent_coverage_notifications,
):
    selected = elegir(client, login_as)

    assert selected.status_code == 201

    reason = "The study is not covered."

    response = responder(
        client,
        login_as,
        resultado="Rechazado",
        motivo=reason,
    )

    assert response.status_code == 200, response.text
    assert response.json()["paciente_avisado"] is True

    assert db.rows("studies")[0]["state"] == "Rechazado"
    assert cobertura(db)["status"] == "Rechazado"
    assert cobertura(db)["rejection_reason"] == reason

    assert db.rows("payments") == []

    notification, _ = assert_persisted_coverage_notification(db)

    assert "rechazó" in notification["message"]
    assert reason in notification["message"]


def test_external_approval_persists_notifications(
    client,
    login_as,
    db,
    modulo,
    persistent_coverage_notifications,
):
    selected = elegir(client, login_as)

    assert selected.status_code == 201

    request = next(iter(modulo.solicitudes.values()))

    request.update(
        estado="autorizada",
        porcentaje_cobertura=72,
    )

    como_administrativo(login_as)

    response = client.post(
        f"{PAY}/estudios/1/autorizacion/actualizar-estado"
    )

    assert response.status_code == 200, response.text
    assert response.json()["actualizado"] is True
    assert response.json()["estado_estudio"] == "Autorizado"
    assert response.json()["porcentaje"] == 72

    assert db.rows("studies")[0]["state"] == "Autorizado"
    assert cobertura(db)["coverage_pct"] == 72

    assert len(db.rows("payments")) == 1

    notification, _ = assert_persisted_coverage_notification(db)

    assert "autorizó" in notification["message"]
    assert "turno" in notification["message"]


def test_external_rejection_persists_notifications(
    client,
    login_as,
    db,
    modulo,
    persistent_coverage_notifications,
):
    selected = elegir(client, login_as)

    assert selected.status_code == 201

    reason = "The medical order is missing."

    request = next(iter(modulo.solicitudes.values()))

    request.update(
        estado="rechazada",
        motivo_rechazo=reason,
    )

    como_administrativo(login_as)

    response = client.post(
        f"{PAY}/estudios/1/autorizacion/actualizar-estado"
    )

    assert response.status_code == 200, response.text
    assert response.json()["actualizado"] is True
    assert response.json()["estado_estudio"] == "Rechazado"

    assert db.rows("studies")[0]["state"] == "Rechazado"
    assert cobertura(db)["rejection_reason"] == reason

    assert db.rows("payments") == []

    notification, _ = assert_persisted_coverage_notification(db)

    assert "rechazó" in notification["message"]
    assert reason in notification["message"]


def test_pending_external_coverage_creates_no_notifications(
    client,
    login_as,
    db,
    modulo,
    persistent_coverage_notifications,
):
    integration = persistent_coverage_notifications

    integration.crear_aviso = Mock(
        wraps=integration.crear_aviso
    )

    selected = elegir(client, login_as)

    assert selected.status_code == 201

    como_administrativo(login_as)

    response = client.post(
        f"{PAY}/estudios/1/autorizacion/actualizar-estado"
    )

    assert response.status_code == 200
    assert response.json()["actualizado"] is False
    assert response.json()["estado_solicitud"] == "pendiente"

    assert db.rows("studies")[0]["state"] == "Creado"
    assert db.rows("payments") == []

    assert_no_coverage_notifications(db)

    integration.crear_aviso.assert_not_called()


@pytest.mark.parametrize(
    "result,reason",
    [
        ("Autorizado", None),
        ("Rechazado", "Coverage rejected."),
    ],
)
def test_repeated_manual_resolution_persists_only_one_notification(
    client,
    login_as,
    db,
    modulo,
    persistent_coverage_notifications,
    result,
    reason,
):
    integration = persistent_coverage_notifications

    integration.crear_aviso = Mock(
        wraps=integration.crear_aviso
    )

    selected = elegir(client, login_as)

    assert selected.status_code == 201

    payload = {"resultado": result}

    if reason is not None:
        payload["motivo"] = reason

    first = responder(client, login_as, **payload)
    second = responder(client, login_as, **payload)

    assert first.status_code == 200
    assert first.json()["paciente_avisado"] is True

    assert second.status_code == 409

    assert_persisted_coverage_notification(db)

    integration.crear_aviso.assert_called_once()


def test_repeated_external_resolution_does_not_duplicate_notifications(
    client,
    login_as,
    db,
    modulo,
    persistent_coverage_notifications,
):
    integration = persistent_coverage_notifications

    integration.crear_aviso = Mock(
        wraps=integration.crear_aviso
    )

    selected = elegir(client, login_as)

    assert selected.status_code == 201

    request = next(iter(modulo.solicitudes.values()))

    request.update(
        estado="autorizada",
        porcentaje_cobertura=72,
    )

    como_administrativo(login_as)

    endpoint = (
        f"{PAY}/estudios/1/autorizacion/actualizar-estado"
    )

    first = client.post(endpoint)

    assert first.status_code == 200
    assert first.json()["actualizado"] is True

    client.post(endpoint)

    assert db.rows("studies")[0]["state"] == "Autorizado"
    assert len(db.rows("payments")) == 1

    assert_persisted_coverage_notification(db)

    integration.crear_aviso.assert_called_once()


def test_failed_external_resolution_creates_no_notifications(
    client,
    login_as,
    db,
    modulo,
    persistent_coverage_notifications,
):
    integration = persistent_coverage_notifications

    integration.crear_aviso = Mock(
        wraps=integration.crear_aviso
    )

    selected = elegir(client, login_as)

    assert selected.status_code == 201

    token = next(iter(modulo.tokens))

    modulo.respuestas[
        f"/simulacion/{token}/autorizar"
    ] = httpx.Response(503)

    response = responder(
        client,
        login_as,
        resultado="Autorizado",
    )

    assert response.status_code == 503

    assert db.rows("studies")[0]["state"] == "Creado"
    assert cobertura(db)["status"] == "Pendiente"
    assert db.rows("payments") == []

    assert_no_coverage_notifications(db)

    integration.crear_aviso.assert_not_called()


def test_failed_external_lookup_creates_no_notifications(
    client,
    login_as,
    db,
    modulo,
    persistent_coverage_notifications,
):
    integration = persistent_coverage_notifications

    integration.crear_aviso = Mock(
        wraps=integration.crear_aviso
    )

    selected = elegir(client, login_as)

    assert selected.status_code == 201

    request_id = next(iter(modulo.solicitudes))

    modulo.respuestas[
        f"/solicitudes/{request_id}"
    ] = httpx.Response(503)

    como_administrativo(login_as)

    response = client.post(
        f"{PAY}/estudios/1/autorizacion/actualizar-estado"
    )

    assert response.status_code == 503

    assert db.rows("studies")[0]["state"] == "Creado"
    assert cobertura(db)["status"] == "Pendiente"
    assert db.rows("payments") == []

    assert_no_coverage_notifications(db)

    integration.crear_aviso.assert_not_called()


@pytest.mark.parametrize(
    "result,reason",
    [
        ("Autorizado", None),
        ("Rechazado", "Coverage rejected."),
    ],
)
def test_coverage_resolution_survives_notification_service_failure(
    client,
    login_as,
    db,
    modulo,
    persistent_coverage_notifications,
    result,
    reason,
):
    integration = persistent_coverage_notifications

    integration.crear_aviso = Mock(
        side_effect=ConnectionError(
            "External notification service unavailable."
        )
    )

    selected = elegir(client, login_as)

    assert selected.status_code == 201

    payload = {"resultado": result}

    if reason is not None:
        payload["motivo"] = reason

    response = responder(client, login_as, **payload)

    assert response.status_code == 200, response.text
    assert response.json()["paciente_avisado"] is False

    assert db.rows("studies")[0]["state"] == result
    assert cobertura(db)["status"] == result

    notifications = db.rows("notifications")

    assert len(notifications) == 1
    assert notifications[0]["user_id"] == "u-lucia"
    assert notifications[0]["study_id"] == 1
    assert notifications[0]["is_read"] is False

    if result == "Autorizado":
        assert len(db.rows("payments")) == 1
    else:
        assert db.rows("payments") == []

    integration.crear_aviso.assert_called_once()


def test_unauthorized_external_lookup_creates_no_notifications(
    client,
    login_as,
    db,
    modulo,
    persistent_coverage_notifications,
):
    integration = persistent_coverage_notifications

    integration.crear_aviso = Mock(
        wraps=integration.crear_aviso
    )

    selected = elegir(client, login_as)

    assert selected.status_code == 201

    request = next(iter(modulo.solicitudes.values()))

    request.update(
        estado="autorizada",
        porcentaje_cobertura=72,
    )

    como_paciente(login_as)

    response = client.post(
        f"{PAY}/estudios/1/autorizacion/actualizar-estado"
    )

    assert response.status_code == 403

    assert db.rows("studies")[0]["state"] == "Creado"
    assert db.rows("payments") == []

    assert_no_coverage_notifications(db)

    integration.crear_aviso.assert_not_called()


# --- Persistent court decision notifications -------------------------------


@pytest.fixture
def persistent_court_decision_notifications(
    db,
    persistent_coverage_notifications,
):
    additional_users = [
        {
            "id": "u-admin-2",
            "email": "admin2@example.com",
            "role": Rol.ADMINISTRATIVO_LABORATORIO,
            "blocked": False,
        },
        {
            "id": "u-admin-blocked",
            "email": "blocked@example.com",
            "role": Rol.ADMINISTRATIVO_LABORATORIO,
            "blocked": True,
        },
        {
            "id": "u-general-admin",
            "email": "general@example.com",
            "role": Rol.ADMINISTRADOR_GENERAL,
            "blocked": False,
        },
    ]

    db.table("users").insert(additional_users).execute()

    return persistent_coverage_notifications


def get_administrative_notifications(db):
    return [
        notification
        for notification in db.rows("notifications")
        if notification["user_id"] in (ADMIN_ID, "u-admin-2")
    ]


def test_court_decision_persists_internal_notifications(
    client,
    login_as,
    db,
    modulo,
    persistent_court_decision_notifications,
):
    response = rechazar_y_adjuntar_demanda(client, login_as)

    assert response.status_code == 201, response.text
    assert response.json()["administrativo_avisado"] is True

    assert db.rows("studies")[0]["state"] == "Rechazado"
    assert cobertura(db)["demand_name"] == "demanda.pdf"

    request = next(iter(modulo.solicitudes.values()))

    assert request["estado"] == "demanda_en_curso"
    assert request["demandas_presentadas"] == 1

    notifications = get_administrative_notifications(db)

    assert len(notifications) == 2

    assert {notification["user_id"] for notification in notifications} == {
        ADMIN_ID,
        "u-admin-2",
    }

    for notification in notifications:
        assert notification["study_id"] == 1
        assert notification["is_read"] is False
        assert "reautorización" in notification["message"]


def test_court_decision_excludes_blocked_users_and_other_roles(
    client,
    login_as,
    db,
    modulo,
    persistent_court_decision_notifications,
):
    response = rechazar_y_adjuntar_demanda(client, login_as)

    assert response.status_code == 201

    recipients = [
        notification["user_id"]
        for notification in db.rows("notifications")
    ]

    assert recipients.count(ADMIN_ID) == 1
    assert recipients.count("u-admin-2") == 1

    # The patient receives the preceding coverage rejection notice.
    assert recipients.count("u-lucia") == 1

    assert "u-admin-blocked" not in recipients
    assert "u-general-admin" not in recipients
    assert "u-doctor" not in recipients


def test_court_decision_creates_no_external_email_deliveries(
    client,
    login_as,
    db,
    modulo,
    persistent_court_decision_notifications,
):
    integration = persistent_court_decision_notifications

    integration.crear_aviso = Mock(
        wraps=integration.crear_aviso
    )

    integration.enviar_aviso = Mock(
        wraps=integration.enviar_aviso
    )

    response = rechazar_y_adjuntar_demanda(client, login_as)

    assert response.status_code == 201
    assert response.json()["administrativo_avisado"] is True

    notifications = get_administrative_notifications(db)

    assert len(notifications) == 2

    deliveries = db.rows("notification_deliveries")

    # Only the preceding coverage rejection generates an email.
    assert len(deliveries) == 1
    assert deliveries[0]["recipient_email"] == LUCIA

    administrative_notification_ids = {
        notification["id"]
        for notification in notifications
    }

    assert all(
        delivery["notification_id"] not in administrative_notification_ids
        for delivery in deliveries
    )

    integration.crear_aviso.assert_called_once()
    integration.enviar_aviso.assert_not_called()


def test_repeated_court_decision_does_not_duplicate_persisted_notifications(
    client,
    login_as,
    db,
    modulo,
    persistent_court_decision_notifications,
):
    first = rechazar_y_adjuntar_demanda(client, login_as)

    assert first.status_code == 201

    second = client.post(
        f"{PAY}/mis-estudios/1/demanda",
        content=PDF,
        headers={"Content-Type": "application/pdf"},
    )

    assert second.status_code == 409
    assert second.json()["code"] == "demanda_ya_enviada"

    assert len(get_administrative_notifications(db)) == 2

    request = next(iter(modulo.solicitudes.values()))

    assert request["demandas_presentadas"] == 1


def test_failed_external_court_decision_creates_no_administrative_notifications(
    client,
    login_as,
    db,
    modulo,
    persistent_court_decision_notifications,
):
    selected = elegir(client, login_as)

    assert selected.status_code == 201

    rejected = responder(
        client,
        login_as,
        resultado="Rechazado",
        motivo="Coverage rejected.",
    )

    assert rejected.status_code == 200

    request_id = next(iter(modulo.solicitudes))

    modulo.respuestas[
        f"/solicitudes/{request_id}/demanda"
    ] = httpx.Response(503)

    como_paciente(login_as)

    response = client.post(
        f"{PAY}/mis-estudios/1/demanda",
        content=PDF,
        headers={"Content-Type": "application/pdf"},
    )

    assert response.status_code == 503
    assert cobertura(db)["demand_name"] is None

    assert get_administrative_notifications(db) == []

    # The previous coverage rejection notice remains unchanged.
    assert len(db.rows("notifications")) == 1
    assert len(db.rows("notification_deliveries")) == 1


def test_new_court_decision_after_rejection_persists_new_notifications(
    client,
    login_as,
    db,
    modulo,
    persistent_court_decision_notifications,
):
    first = rechazar_y_adjuntar_demanda(client, login_as)

    assert first.status_code == 201

    first_notification_ids = {
        notification["id"]
        for notification in get_administrative_notifications(db)
    }

    assert len(first_notification_ids) == 2

    rejected = responder(
        client,
        login_as,
        resultado="Rechazado",
        motivo="The appeal was rejected.",
    )

    assert rejected.status_code == 200

    como_paciente(login_as)

    second = client.post(
        f"{PAY}/mis-estudios/1/demanda",
        content=PDF,
        headers={"Content-Type": "application/pdf"},
    )

    assert second.status_code == 201, second.text
    assert second.json()["administrativo_avisado"] is True

    notifications = get_administrative_notifications(db)

    assert len(notifications) == 4

    for user_id in (ADMIN_ID, "u-admin-2"):
        assert sum(
            notification["user_id"] == user_id
            for notification in notifications
        ) == 2

    notification_ids = {
        notification["id"]
        for notification in notifications
    }

    assert len(notification_ids) == 4
    assert first_notification_ids.issubset(notification_ids)

    request = next(iter(modulo.solicitudes.values()))

    assert request["demandas_presentadas"] == 2

    # Two coverage rejections, but no external court decision emails.
    deliveries = db.rows("notification_deliveries")

    assert len(deliveries) == 2

    assert all(
        delivery["recipient_email"] == LUCIA
        for delivery in deliveries
    )


def test_court_decision_survives_notification_persistence_failure(
    client,
    login_as,
    db,
    modulo,
    monkeypatch,
    persistent_court_decision_notifications,
):
    selected = elegir(client, login_as)

    assert selected.status_code == 201

    rejected = responder(
        client,
        login_as,
        resultado="Rechazado",
        motivo="Coverage rejected.",
    )

    assert rejected.status_code == 200

    from app.modules.avisos.repositorio_supabase import (
        RepositorioAvisosSupabase,
    )

    failed_create = Mock(
        side_effect=ConnectionError(
            "Notification repository unavailable."
        )
    )

    monkeypatch.setattr(
        RepositorioAvisosSupabase,
        "crear_notificacion",
        failed_create,
    )

    como_paciente(login_as)

    response = client.post(
        f"{PAY}/mis-estudios/1/demanda",
        content=PDF,
        headers={"Content-Type": "application/pdf"},
    )

    assert response.status_code == 201, response.text
    assert response.json()["administrativo_avisado"] is False

    assert db.rows("studies")[0]["state"] == "Rechazado"
    assert cobertura(db)["demand_name"] is not None

    request = next(iter(modulo.solicitudes.values()))

    assert request["estado"] == "demanda_en_curso"

    assert get_administrative_notifications(db) == []
    assert failed_create.call_count == 2