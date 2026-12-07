"""Robustness of the clients of the external modules: SNOMED, CDSS and the obras sociales listing."""

import time

import httpx
import pytest

from app.core.config import get_settings
from app.core.enums import Rol
from app.integrations import cdss, snomed
from app.integrations.avisos import obtener_avisos
from app.integrations.obras_sociales import ObraSocial, obtener_obras_sociales
from app.main import app
from app.modules.presupuesto_pago import paciente
from app.modules.presupuesto_pago.repositorio import obtener_repositorio
from app.modules.presupuesto_pago.repositorio_memoria import RepositorioEstudiosEnMemoria
from tests.fakes import AvisosEspia, ObrasSocialesFalsa

# --- SNOMED -------------------------------------------------------------------------------------


@pytest.fixture
def snomed_real(monkeypatch):
    monkeypatch.setenv("SNOMED_URL", "http://snomed.test/sintomas")
    monkeypatch.setenv("SNOMED_APIKEY", "clave-falsa")
    get_settings.cache_clear()
    llamadas = []

    def get(url, **kwargs):
        llamadas.append((url, kwargs))
        return httpx.Response(
            200,
            json={"resultados": [{"sctid": 1, "termino_preferido": "Hipotonía"}]},
            request=httpx.Request("GET", url),
        )

    monkeypatch.setattr(snomed.httpx, "get", get)
    yield llamadas
    get_settings.cache_clear()


@pytest.mark.parametrize("texto", ["", "a", "ab", "  ab  ", "   "])
def test_a_search_with_less_than_3_characters_is_empty_and_does_not_call_the_module(
    snomed_real, texto
):
    assert snomed.SnomedReal().buscar_terminos(texto) == {"items": [], "has_more": False}
    assert snomed_real == []


def test_a_search_with_3_characters_calls_the_module(snomed_real):
    resultado = snomed.SnomedReal().buscar_terminos("hip")

    assert [i["term"] for i in resultado["items"]] == ["Hipotonía"]
    assert len(snomed_real) == 1


# --- CDSS ---------------------------------------------------------------------------------------


@pytest.fixture
def cdss_real(monkeypatch):
    monkeypatch.setenv("CDSS_URL", "http://cdss.test")
    monkeypatch.setenv("CDSS_APIKEY", "clave-falsa")
    get_settings.cache_clear()
    registro = {"llamadas": [], "plazos": [], "fallos": []}

    def responder(metodo):
        def _enviar(url, **kwargs):
            registro["llamadas"].append((metodo, url.rsplit("/", 2)[-1]))
            registro["plazos"].append(kwargs["timeout"])
            if registro["fallos"]:
                fallo = registro["fallos"].pop(0)
                if isinstance(fallo, Exception):
                    raise fallo
                return httpx.Response(fallo, request=httpx.Request(metodo, url))
            cuerpo = {"patologias": [{"codigo": "FABRY"}]} if metodo == "POST" else {}
            return httpx.Response(200, json=cuerpo, request=httpx.Request(metodo, url))

        return _enviar

    monkeypatch.setattr(cdss.httpx, "put", responder("PUT"))
    monkeypatch.setattr(cdss.httpx, "post", responder("POST"))
    yield registro
    get_settings.cache_clear()


def diagnosticar():
    return cdss.CdssReal().sintomas_a_patologia(["1"], "menor_diferencia")


def test_the_timeout_for_the_cold_start_is_45_seconds(cdss_real):
    assert diagnosticar() == ["FABRY"]
    assert cdss_real["plazos"] == [45, 45]


def test_the_strategy_is_set_before_each_diagnosis(cdss_real):
    diagnosticar()

    assert [m for m, _ in cdss_real["llamadas"]] == ["PUT", "POST"]


@pytest.mark.parametrize("fallo", [httpx.ReadTimeout("lento"), httpx.ConnectError("sin red")])
def test_a_timeout_or_a_connection_error_is_retried_once(cdss_real, fallo):
    cdss_real["fallos"] = [fallo]

    assert diagnosticar() == ["FABRY"]
    # the strategy is set again before the second try
    assert [m for m, _ in cdss_real["llamadas"]] == ["PUT", "PUT", "POST"]


def test_a_second_failure_is_not_hidden(cdss_real):
    cdss_real["fallos"] = [httpx.ReadTimeout("lento"), httpx.ReadTimeout("lento")]

    with pytest.raises(httpx.ReadTimeout):
        diagnosticar()
    assert len(cdss_real["llamadas"]) == 2


@pytest.mark.parametrize("status", [502, 503, 504])
def test_a_gateway_error_is_retried_once_setting_the_strategy_again(cdss_real, status):
    cdss_real["fallos"] = [status]

    assert diagnosticar() == ["FABRY"]
    assert [m for m, _ in cdss_real["llamadas"]] == ["PUT", "PUT", "POST"]


def test_a_gateway_error_on_the_diagnosis_itself_is_retried_from_the_strategy(cdss_real):
    # The PUT answers, the POST gets a 503: the second try starts again with the PUT.
    cdss_real["fallos"] = [200, 503]

    assert diagnosticar() == ["FABRY"]
    assert [m for m, _ in cdss_real["llamadas"]] == ["PUT", "POST", "PUT", "POST"]


def test_a_gateway_error_twice_is_not_hidden(cdss_real):
    cdss_real["fallos"] = [503, 502]

    with pytest.raises(httpx.HTTPStatusError):
        diagnosticar()
    assert len(cdss_real["llamadas"]) == 2


@pytest.mark.parametrize("status", [400, 401, 404, 422, 500])
def test_a_4xx_or_a_500_is_never_retried(cdss_real, status):
    cdss_real["fallos"] = [status]

    with pytest.raises(httpx.HTTPStatusError):
        diagnosticar()
    assert len(cdss_real["llamadas"]) == 1


# --- obras sociales listing ---------------------------------------------------------------------


class ObrasSocialesLenta(ObrasSocialesFalsa):
    """A module that answers after a while."""

    def __init__(self, demora: float, cantidad: int = 1):
        super().__init__()
        self.demora = demora
        self.cantidad = cantidad
        self.pedidos = []

    def listar_obras_sociales(self, por_pagina=100, buscar=None):
        self.pedidos.append((por_pagina, buscar))
        time.sleep(self.demora)
        return [ObraSocial(str(i), f"Obra social {i}", 50.0) for i in range(self.cantidad)]


@pytest.fixture
def con_obras(login_as):
    def _instalar(modulo):
        app.dependency_overrides[obtener_repositorio] = RepositorioEstudiosEnMemoria
        app.dependency_overrides[obtener_avisos] = AvisosEspia
        app.dependency_overrides[obtener_obras_sociales] = lambda: modulo
        login_as(Rol.PACIENTE, email="lucia.fernandez@example.com")

    return _instalar


def test_a_slow_module_is_a_friendly_503_and_not_a_hanging_screen(client, con_obras, monkeypatch):
    monkeypatch.setattr(paciente, "LISTADO_PLAZO_SECONDS", 0.2)
    con_obras(ObrasSocialesLenta(demora=1.5))

    inicio = time.monotonic()
    r = client.get("/presupuesto_pago/obras-sociales")

    assert time.monotonic() - inicio < 1.0
    assert r.status_code == 503
    assert "obras_sociales" in r.text


def test_the_listing_asks_for_a_page_of_50_and_returns_at_most_100(client, con_obras):
    modulo = ObrasSocialesLenta(demora=0, cantidad=250)
    con_obras(modulo)

    r = client.get("/presupuesto_pago/obras-sociales")

    assert r.status_code == 200
    assert len(r.json()) == 100
    assert modulo.pedidos == [(50, None)]


def test_a_fast_module_answers_normally(client, con_obras):
    con_obras(ObrasSocialesLenta(demora=0, cantidad=3))

    assert len(client.get("/presupuesto_pago/obras-sociales").json()) == 3


def test_the_real_listing_gives_up_when_the_whole_listing_takes_too_long(monkeypatch):
    from app.integrations import obras_sociales as modulo
    from app.integrations.obras_sociales import ObrasSocialesReal, ObrasSocialesTimeout

    monkeypatch.setenv("OBRAS_SOCIALES_URL", "http://obras.test")
    monkeypatch.setenv("OBRAS_SOCIALES_APIKEY", "clave-falsa")
    get_settings.cache_clear()
    pedidos = []

    def lenta(request):
        pedidos.append(request)
        return httpx.Response(
            200, json={"datos": [{"id": 1, "nombre": "OSDE"}], "total_paginas": 4}
        )

    # The deadline is already over when the first page is about to be asked.
    monkeypatch.setattr(modulo, "LISTADO_PLAZO_SECONDS", 0)
    try:
        with pytest.raises(ObrasSocialesTimeout):
            ObrasSocialesReal(transport=httpx.MockTransport(lenta)).listar_obras_sociales()
    finally:
        get_settings.cache_clear()
    assert pedidos == []


def test_the_real_listing_reads_at_most_the_pages_it_is_allowed(monkeypatch):
    from app.integrations.obras_sociales import MAX_PAGES, ObrasSocialesReal

    monkeypatch.setenv("OBRAS_SOCIALES_URL", "http://obras.test")
    monkeypatch.setenv("OBRAS_SOCIALES_APIKEY", "clave-falsa")
    get_settings.cache_clear()
    pedidos = []

    def infinita(request):
        pedidos.append(request)
        return httpx.Response(
            200, json={"datos": [{"id": len(pedidos), "nombre": "X"}], "total_paginas": 999}
        )

    try:
        obras = ObrasSocialesReal(transport=httpx.MockTransport(infinita)).listar_obras_sociales(
            por_pagina=50
        )
    finally:
        get_settings.cache_clear()
    assert len(pedidos) == MAX_PAGES
    assert len(obras) == MAX_PAGES
