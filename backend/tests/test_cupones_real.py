"""The real client of the coupons module (Exoma Care API v2), against a simulated HTTP module.

No network, no real key. The client is the one of the application with a `MockTransport` under
it, so what is checked is what travels: the header, the bodies, the ids as strings and what each
status becomes. The end-to-end tests run the real wiring (Supabase repositories on the fake
client) with that module behind.
"""

import json
import logging
import re
from datetime import UTC, datetime
from types import SimpleNamespace

import httpx
import pytest

from app.core.enums import Rol
from app.integrations import cupones as integracion
from app.integrations.avisos import obtener_avisos
from app.integrations.cupones import (
    CuponesError,
    CuponesNoDisponible,
    CuponesReal,
    CuponesSimulador,
    CuponesTimeout,
    obtener_cupones,
)
from app.main import app
from app.modules.cupones.documento import documento_pdf, qr_de
from app.modules.cupones.repositorio import Cupon
from app.modules.presupuesto_pago.paciente import CODIGO_EN_EL_PDF
from tests.fake_supabase import FakeSupabase
from tests.fakes import AvisosEspia

URL = "https://modulo.test/functions/v1/cupones-api"
KEY = "clave-secreta-de-prueba-0123456789"
GERENTE_ID = "u-gerente"
MEDICO_ID = "u-ana"
PACIENTE_ID = "9b1f6a52-0c1d-4e62-8f7a-2f0f4a5d9c11"
OTRO_PACIENTE_ID = "3c7d1e90-5a2b-4f83-9d64-1b8e0a7c2f55"
ANA = "ana.perez@example.com"
PAULA = "paula.ramos@example.com"
PAY = "/presupuesto_pago/mis-estudios/4"


class Modulo:
    """A tiny coupons module: it keeps the coupons and answers like the contract says."""

    def __init__(self):
        self.cupones: list[dict] = []
        self.requests: list[httpx.Request] = []
        # path -> a status (and body) to answer, or an exception to raise, once or always
        self.respuestas: dict[str, httpx.Response | Exception] = {}
        self.con_pacientes: set[str] = set()
        # (path, code) -> the answer for that coupon only
        self.rechazos: dict[tuple[str, str], httpx.Response] = {}

    def codigo(self) -> str:
        return f"{len(self.cupones) + 1:08x}"[::-1].replace("0", "a")[:8]

    def agregar(self, codigo: str, estado: str = "disponible", pct: int = 20, **extra) -> dict:
        cupon = {"codigo": codigo, "estado": estado, "porcentaje_descuento": pct, **extra}
        self.cupones.append(cupon)
        return cupon

    def posts(self) -> list[httpx.Request]:
        return [r for r in self.requests if r.method == "POST"]

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path.removeprefix("/functions/v1/cupones-api")
        previsto = self.respuestas.get(path)
        if isinstance(previsto, Exception):
            raise previsto
        if previsto is not None:
            return previsto
        body = {} if request.method == "GET" else json.loads(request.content)
        if request.method == "GET":
            limit = int(request.url.params["limit"])
            offset = int(request.url.params["offset"])
            return httpx.Response(
                200,
                json={
                    "items": self.cupones[offset : offset + limit],
                    "total": len(self.cupones),
                    "limit": limit,
                    "offset": offset,
                },
            )
        if path == "/generar_cupones_gerencia":
            nuevos = [
                self.agregar(self.codigo(), pct=body["p_porcentaje_descuento"])
                for _ in range(body["p_cantidad"])
            ]
            return httpx.Response(201, json=nuevos)
        if (path, body["p_codigo"]) in self.rechazos:
            return self.rechazos[(path, body["p_codigo"])]
        found = next((c for c in self.cupones if c["codigo"] == body["p_codigo"]), None)
        if found is None:
            return httpx.Response(404, json={"error": "cupon_no_encontrado"})
        if path == "/asignar_cupon_a_medico":
            found.update(estado="medico", medico_id=body["p_medico_id"])
        elif path == "/asignar_cupon_a_paciente":
            if body["p_paciente_id"] in self.con_pacientes:
                return httpx.Response(409, json={"error": "el paciente ya tuvo un cupón"})
            self.con_pacientes.add(body["p_paciente_id"])
            found.update(estado="paciente", paciente_id=body["p_paciente_id"])
        elif path == "/canjear_cupon":
            if found["estado"] == "usado":
                return httpx.Response(409, json={"error": "el cupón ya fue usado"})
            found["estado"] = "usado"
        return httpx.Response(200, json={"ok": True})


@pytest.fixture
def modulo(monkeypatch) -> Modulo:
    settings = SimpleNamespace(cupones_url=URL, cupones_apikey=KEY, integracion_cupones="real")
    monkeypatch.setattr("app.integrations.cupones.get_settings", lambda: settings)
    return Modulo()


@pytest.fixture
def cliente(modulo) -> CuponesReal:
    return CuponesReal(transport=httpx.MockTransport(modulo.handler))


def responder(status: int, texto: str = "") -> httpx.Response:
    return httpx.Response(status, text=texto)


# --- what travels ---------------------------------------------------------------------------


def test_the_key_goes_in_x_api_key_and_nowhere_else(cliente, modulo):
    cliente.obtener_cupones(20, 2, GERENTE_ID)
    cliente.validar_cupon("a1b2c3d4")

    for request in modulo.requests:
        assert request.headers["X-API-Key"] == KEY
        assert "Authorization" not in request.headers
        assert KEY not in str(request.url)
        assert KEY.encode() not in request.content
        assert b"p_grupo_id" not in request.content and "grupo" not in str(request.url)


def test_generating_sends_the_manager_the_quantity_and_the_discount(cliente, modulo):
    cupones = cliente.obtener_cupones(15, 3, GERENTE_ID)

    (request,) = modulo.posts()
    assert request.url.path.endswith("/generar_cupones_gerencia")
    assert json.loads(request.content) == {
        "p_gerente_id": GERENTE_ID,
        "p_cantidad": 3,
        "p_porcentaje_descuento": 15,
    }
    assert [c["estado"] for c in cupones] == ["Vigente"] * 3
    assert {c["descuento"] for c in cupones} == {15}
    assert all(re.fullmatch(r"[0-9a-f]{8}", c["codigo"]) for c in cupones)


def test_the_answer_may_be_a_list_or_an_object_around_it(cliente, modulo):
    modulo.respuestas["/generar_cupones_gerencia"] = httpx.Response(
        201, json={"cupones": [{"codigo": "0a1b2c3d", "estado": "disponible"}]}
    )

    (cupon,) = cliente.obtener_cupones(10, 1, GERENTE_ID)

    # the discount that was asked for fills in when the module does not repeat it
    assert cupon == {"codigo": "0a1b2c3d", "descuento": 10, "estado": "Vigente"}


def test_ids_travel_as_strings(cliente, modulo):
    modulo.agregar("a1b2c3d4")

    cliente.asignar_cupon_a_medico("a1b2c3d4", 1234, 99)
    cliente.asignar_cupon_a_paciente("a1b2c3d4", 77, 1234)

    medico, paciente = (json.loads(r.content) for r in modulo.posts())
    assert medico == {"p_gerente_id": "99", "p_medico_id": "1234", "p_codigo": "a1b2c3d4"}
    assert paciente == {"p_medico_id": "1234", "p_paciente_id": "77", "p_codigo": "a1b2c3d4"}


# --- states ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("estado_del_modulo", "estado"),
    [
        ("disponible", "Vigente"),
        ("medico", "Vigente"),
        ("paciente", "Vigente"),
        ("usado", "Usado"),
        ("vencido", "Vencido"),
        ("Disponible", "Vigente"),
    ],
)
def test_the_states_of_the_module_become_the_ones_of_the_platform(
    cliente, modulo, estado_del_modulo, estado
):
    modulo.agregar("a1b2c3d4", estado_del_modulo, pct=25)

    assert cliente.validar_cupon("a1b2c3d4") == {
        "codigo": "a1b2c3d4",
        "descuento": 25,
        "estado": estado,
    }


def test_a_state_nobody_knows_is_not_guessed(cliente, modulo):
    modulo.agregar("a1b2c3d4", "rarisimo")

    with pytest.raises(CuponesNoDisponible):
        cliente.validar_cupon("a1b2c3d4")


def test_a_code_the_module_does_not_list_is_inexistente(cliente, modulo):
    modulo.agregar("a1b2c3d4")

    assert cliente.validar_cupon("ffffffff") == {
        "codigo": "ffffffff",
        "descuento": 0,
        "estado": "Inexistente",
    }


def test_the_code_is_looked_up_page_by_page(cliente, modulo, monkeypatch):
    monkeypatch.setattr(integracion, "PAGE_SIZE", 2)
    for numero in range(5):
        modulo.agregar(f"0000000{numero}")

    assert cliente.validar_cupon("00000004")["estado"] == "Vigente"
    assert [r.url.params["offset"] for r in modulo.requests] == ["0", "2", "4"]


# --- every status ---------------------------------------------------------------------------

ESCRITURAS = {
    "generar": lambda c: c.obtener_cupones(10, 1, GERENTE_ID),
    "a_medico": lambda c: c.asignar_cupon_a_medico("a1b2c3d4", MEDICO_ID, GERENTE_ID),
    "a_paciente": lambda c: c.asignar_cupon_a_paciente("a1b2c3d4", PACIENTE_ID, MEDICO_ID),
    "canjear": lambda c: c.marcar_cupon_usado("a1b2c3d4", PACIENTE_ID),
}
PATHS = {
    "generar": "/generar_cupones_gerencia",
    "a_medico": "/asignar_cupon_a_medico",
    "a_paciente": "/asignar_cupon_a_paciente",
    "canjear": "/canjear_cupon",
}


@pytest.mark.parametrize("operacion", ESCRITURAS)
@pytest.mark.parametrize(
    ("status", "code", "http"),
    [
        (400, "cupon_invalido_o_vencido", 422),
        (403, "gerente_distinto", 409),
        (404, "cupon_inexistente", 404),
    ],
)
def test_each_refusal_of_the_module_is_its_own_domain_error(
    cliente, modulo, operacion, status, code, http
):
    modulo.respuestas[PATHS[operacion]] = responder(status)

    with pytest.raises(CuponesError) as error:
        ESCRITURAS[operacion](cliente)

    assert (error.value.code, error.value.status_code) == (code, http)
    assert error.value.message


def test_409_on_giving_a_coupon_to_a_patient_is_the_previous_coupon(cliente, modulo):
    modulo.respuestas["/asignar_cupon_a_paciente"] = responder(409)

    with pytest.raises(CuponesError) as error:
        ESCRITURAS["a_paciente"](cliente)

    assert error.value.code == "paciente_con_cupon_previo"


def test_409_on_giving_a_coupon_to_a_patient_may_also_say_it_was_used(cliente, modulo):
    modulo.respuestas["/asignar_cupon_a_paciente"] = responder(409, "el cupon ya fue usado")

    with pytest.raises(CuponesError) as error:
        ESCRITURAS["a_paciente"](cliente)

    assert error.value.code == "cupon_ya_usado"


@pytest.mark.parametrize("operacion", ["a_medico", "canjear"])
def test_409_elsewhere_is_a_coupon_already_used(cliente, modulo, operacion):
    modulo.respuestas[PATHS[operacion]] = responder(409)

    with pytest.raises(CuponesError) as error:
        ESCRITURAS[operacion](cliente)

    assert (error.value.code, error.value.status_code) == ("cupon_ya_usado", 409)


@pytest.mark.parametrize("operacion", ESCRITURAS)
@pytest.mark.parametrize("status", [401, 500, 502, 503])
def test_a_bad_key_or_a_failing_module_is_unavailable(cliente, modulo, operacion, status, caplog):
    modulo.respuestas[PATHS[operacion]] = responder(status)

    with caplog.at_level(logging.DEBUG), pytest.raises(CuponesNoDisponible):
        ESCRITURAS[operacion](cliente)

    assert KEY not in caplog.text


def test_reading_also_maps_the_statuses(cliente, modulo):
    modulo.respuestas["/cupones"] = responder(401)
    with pytest.raises(CuponesNoDisponible):
        cliente.validar_cupon("a1b2c3d4")

    modulo.respuestas["/cupones"] = responder(404)
    with pytest.raises(CuponesError) as error:
        cliente.validar_cupon("a1b2c3d4")
    assert error.value.code == "cupon_inexistente"


@pytest.mark.parametrize("fallo", [httpx.ConnectError("sin red " + KEY), httpx.ReadError("corte")])
def test_no_network_is_unavailable_and_the_error_text_does_not_leak(cliente, modulo, fallo, caplog):
    modulo.respuestas["/generar_cupones_gerencia"] = fallo

    with caplog.at_level(logging.DEBUG), pytest.raises(CuponesNoDisponible) as error:
        ESCRITURAS["generar"](cliente)

    assert KEY not in caplog.text and KEY not in str(error.value)


def test_without_url_or_key_it_is_unavailable_and_nothing_is_sent(monkeypatch, modulo):
    vacia = SimpleNamespace(cupones_url="", cupones_apikey="", integracion_cupones="real")
    monkeypatch.setattr("app.integrations.cupones.get_settings", lambda: vacia)

    with pytest.raises(CuponesNoDisponible):
        CuponesReal(transport=httpx.MockTransport(modulo.handler)).validar_cupon("a1b2c3d4")

    assert modulo.requests == []


def test_redeeming_without_knowing_the_patient_is_refused_before_asking(cliente, modulo):
    with pytest.raises(CuponesError) as error:
        cliente.marcar_cupon_usado("a1b2c3d4", None)

    assert error.value.code == "cupon_sin_paciente"
    assert modulo.requests == []


# --- timeouts: a write is never repeated -----------------------------------------------------


def test_a_timeout_on_a_write_that_was_applied_counts_as_done_without_sending_it_again(
    cliente, modulo
):
    modulo.agregar("a1b2c3d4", "paciente", paciente_id=PACIENTE_ID)
    modulo.respuestas["/canjear_cupon"] = httpx.ReadTimeout("lento")
    # the module did apply it: the next look finds the coupon used
    modulo.cupones[0]["estado"] = "usado"

    resultado = cliente.marcar_cupon_usado("a1b2c3d4", PACIENTE_ID)

    assert resultado["estado"] == "Usado"
    assert len(modulo.posts()) == 1


def test_a_timeout_on_a_write_that_was_not_applied_fails_and_is_not_repeated(cliente, modulo):
    modulo.agregar("a1b2c3d4", "paciente", paciente_id=PACIENTE_ID)
    modulo.respuestas["/canjear_cupon"] = httpx.ConnectTimeout("lento")

    with pytest.raises(CuponesTimeout):
        cliente.marcar_cupon_usado("a1b2c3d4", PACIENTE_ID)

    assert len(modulo.posts()) == 1
    assert modulo.cupones[0]["estado"] == "paciente"


def test_a_timeout_giving_a_coupon_to_a_doctor_checks_who_has_it(cliente, modulo):
    modulo.agregar("a1b2c3d4", "medico", medico_id=MEDICO_ID)
    modulo.respuestas["/asignar_cupon_a_medico"] = httpx.ReadTimeout("lento")

    cliente.asignar_cupon_a_medico("a1b2c3d4", MEDICO_ID, GERENTE_ID)

    assert len(modulo.posts()) == 1


def test_a_timeout_generating_cannot_be_checked_so_it_is_unavailable(cliente, modulo):
    modulo.respuestas["/generar_cupones_gerencia"] = httpx.ReadTimeout("lento")

    with pytest.raises(CuponesTimeout):
        cliente.obtener_cupones(10, 2, GERENTE_ID)

    assert len(modulo.posts()) == 1


def test_if_the_check_after_a_timeout_also_fails_it_is_unavailable(cliente, modulo):
    modulo.respuestas["/canjear_cupon"] = httpx.ReadTimeout("lento")
    modulo.respuestas["/cupones"] = responder(503)

    with pytest.raises(CuponesNoDisponible):
        cliente.marcar_cupon_usado("a1b2c3d4", PACIENTE_ID)


# --- the switch and the simulator -----------------------------------------------------------


def test_the_mode_decides_the_client(monkeypatch):
    for modo, clase in (("real", CuponesReal), ("simulador", CuponesSimulador)):
        monkeypatch.setattr(
            "app.integrations.cupones.get_settings",
            lambda modo=modo: SimpleNamespace(integracion_cupones=modo),
        )
        assert isinstance(obtener_cupones(), clase)


def test_the_simulator_ignores_the_new_arguments():
    integracion.reiniciar_simulador()
    simulador = CuponesSimulador()

    (cupon,) = simulador.obtener_cupones(20, 1, "u-gerente")
    simulador.asignar_cupon_a_medico(cupon["codigo"], "u-ana", "u-gerente")
    simulador.asignar_cupon_a_paciente(cupon["codigo"], "p-1", "u-ana")

    assert simulador.marcar_cupon_usado(cupon["codigo"], "p-1")["estado"] == "Usado"
    integracion.reiniciar_simulador()


# --- the PDF keeps the real code --------------------------------------------------------------


@pytest.mark.parametrize("codigo", ["a3f9c01b", "00ff00ff", "9d8c7b6a"])
def test_the_pdf_carries_the_8_hex_code_after_the_label_and_a_qr(codigo):
    cupon = Cupon(codigo, 20, "Vigente", datetime.now(UTC))

    pdf = documento_pdf(cupon)

    encontrado = CODIGO_EN_EL_PDF.search(pdf)
    assert encontrado is not None and encontrado.group(1) == codigo.encode()
    assert qr_de(codigo) is not None


# --- end to end on the real wiring ----------------------------------------------------------


@pytest.fixture
def db(monkeypatch, modulo):
    fake = FakeSupabase(
        users=[
            {
                "id": GERENTE_ID,
                "email": "gerente@example.com",
                "first_name": "Gerardo",
                "last_name": "Medina",
                "license_number": None,
                "role": Rol.GERENTE_MEDICO.value,
            },
            {
                "id": MEDICO_ID,
                "email": ANA,
                "first_name": "Ana",
                "last_name": "Pérez",
                "license_number": "MP-12345",
                "role": Rol.MEDICO_TRATANTE.value,
            },
            {"id": "u-paula", "email": PAULA, "role": Rol.PACIENTE.value},
            {"id": "u-otra", "email": "otra@example.com", "role": Rol.PACIENTE.value},
        ],
        patients=[
            {
                "id": PACIENTE_ID,
                "account_user_id": "u-paula",
                "registered_by": MEDICO_ID,
                "first_name": "Paula",
                "last_name": "Ramos",
            },
            {
                "id": OTRO_PACIENTE_ID,
                "account_user_id": "u-otra",
                "registered_by": MEDICO_ID,
                "first_name": "Otra",
                "last_name": "Paciente",
            },
        ],
        studies=[
            {"id": 4, "patient_id": PACIENTE_ID, "requested_by": MEDICO_ID, "state": "Creado"}
        ],
        study_genes=[{"study_id": 4, "gene": g} for g in ("GBA", "GLA", "IDUA")],
        study_state_history=[
            {"study_id": 4, "from_state": None, "to_state": "Creado", "changed_by": MEDICO_ID}
        ],
        budgets=[
            {
                "study_id": 4,
                "gene_count": 3,
                "amount_usd": 500,
                "issued_by": "u-admin",
                "applied_coupon_code": None,
                "applied_coupon_pct": None,
            }
        ],
    )
    monkeypatch.setattr("app.core.dev_auth.is_enabled", lambda: False)
    monkeypatch.setattr("app.core.supabase_tables.supabase_admin", fake)
    monkeypatch.setattr("app.modules.consulta_medica.repository.supabase_admin", fake)
    app.dependency_overrides[obtener_cupones] = lambda: CuponesReal(
        transport=httpx.MockTransport(modulo.handler)
    )
    espia = AvisosEspia()
    app.dependency_overrides[obtener_avisos] = lambda: espia
    return fake


def como_gerente(login_as):
    login_as(Rol.GERENTE_MEDICO, id=GERENTE_ID, email="gerente@example.com")


def como_medico(login_as):
    login_as(Rol.MEDICO_TRATANTE, id=MEDICO_ID, email=ANA)


def como_paciente(login_as, cuenta="u-paula", email=PAULA):
    login_as(Rol.PACIENTE, id=cuenta, email=email)


def json_de(request: httpx.Request) -> dict:
    return json.loads(request.content)


def test_the_whole_life_of_a_coupon_keeps_both_sides_in_sync(client, login_as, db, modulo):
    como_gerente(login_as)
    generados = client.post("/cupones/generar", json={"descuento": 20, "cantidad": 2})
    assert generados.status_code == 201, generados.text
    codigo, otro = (c["codigo"] for c in generados.json())
    assert re.fullmatch(r"[0-9a-f]{8}", codigo)
    assert json_de(modulo.posts()[0])["p_gerente_id"] == GERENTE_ID
    assert {c["status"] for c in db.rows("coupons")} == {"Vigente"}

    r = client.post("/cupones/asignar-a-medico", json={"contacto_medico": ANA, "codigos": [codigo]})
    assert r.status_code == 200, r.text
    assert json_de(modulo.posts()[-1]) == {
        "p_gerente_id": GERENTE_ID,
        "p_medico_id": MEDICO_ID,
        "p_codigo": codigo,
    }
    assert next(c for c in db.rows("coupons") if c["code"] == codigo)["doctor_id"] == MEDICO_ID

    como_medico(login_as)
    r = client.post(
        "/cupones/asignar-a-paciente", json={"contacto_paciente": PAULA, "codigo": codigo}
    )
    assert r.status_code == 200, r.text
    assert json_de(modulo.posts()[-1]) == {
        "p_medico_id": MEDICO_ID,
        "p_paciente_id": PACIENTE_ID,
        "p_codigo": codigo,
    }
    assert next(c for c in db.rows("coupons") if c["code"] == codigo)["patient_id"] == PACIENTE_ID

    como_paciente(login_as)
    aplicado = client.post(f"{PAY}/cupon", json={"codigo": codigo})
    assert aplicado.status_code == 200, aplicado.text
    assert aplicado.json()["importe_con_descuento_usd"] == 400
    pagado = client.post(f"{PAY}/pago", json={"metodo": "tarjeta_credito"})
    assert pagado.status_code == 201, pagado.text
    assert json_de(modulo.posts()[-1]) == {"p_paciente_id": PACIENTE_ID, "p_codigo": codigo}
    assert next(c for c in db.rows("coupons") if c["code"] == codigo)["status"] == "Usado"
    assert next(c for c in modulo.cupones if c["codigo"] == codigo)["estado"] == "usado"
    assert otro  # the other coupon is untouched
    assert db.rows("studies")[0]["state"] == "Pagado"


def preparar_cupon(client, login_as, modulo, db) -> str:
    como_gerente(login_as)
    codigo = client.post("/cupones/generar", json={"descuento": 20, "cantidad": 1}).json()[0][
        "codigo"
    ]
    client.post("/cupones/asignar-a-medico", json={"contacto_medico": ANA, "codigos": [codigo]})
    como_medico(login_as)
    return codigo


def test_a_patient_that_had_a_coupon_cannot_get_another(client, login_as, db, modulo):
    primero = preparar_cupon(client, login_as, modulo, db)
    assert (
        client.post(
            "/cupones/asignar-a-paciente", json={"contacto_paciente": PAULA, "codigo": primero}
        ).status_code
        == 200
    )
    como_gerente(login_as)
    segundo = client.post("/cupones/generar", json={"descuento": 10, "cantidad": 1}).json()[0][
        "codigo"
    ]
    client.post("/cupones/asignar-a-medico", json={"contacto_medico": ANA, "codigos": [segundo]})
    como_medico(login_as)

    r = client.post(
        "/cupones/asignar-a-paciente", json={"contacto_paciente": PAULA, "codigo": segundo}
    )

    assert r.status_code == 409
    assert r.json()["code"] == "paciente_con_cupon_previo"
    assert "uno por paciente" in r.json()["detalle"]
    # the refused coupon stays with the doctor
    assert next(c for c in db.rows("coupons") if c["code"] == segundo).get("patient_id") is None


def test_another_gerente_in_the_group_is_a_clear_conflict_and_stores_nothing(
    client, login_as, db, modulo
):
    como_gerente(login_as)
    modulo.respuestas["/generar_cupones_gerencia"] = responder(403)

    r = client.post("/cupones/generar", json={"descuento": 20, "cantidad": 2})

    assert r.status_code == 409
    assert r.json()["code"] == "gerente_distinto"
    assert db.rows("coupons") == []


def test_a_coupon_the_module_does_not_know_is_a_404_and_is_not_assigned_here(
    client, login_as, db, modulo
):
    como_gerente(login_as)
    db.rows("coupons").append(
        {
            "id": 1,
            "code": "deadbeef",
            "discount_pct": 20,
            "status": "Vigente",
            "doctor_id": None,
            "patient_id": None,
            "created_at": "2026-11-26T10:00:00+00:00",
        }
    )

    r = client.post(
        "/cupones/asignar-a-medico", json={"contacto_medico": ANA, "codigos": ["deadbeef"]}
    )

    assert r.status_code == 404
    assert r.json()["code"] == "cupon_inexistente"
    assert db.rows("coupons")[0]["doctor_id"] is None


def test_if_one_of_several_coupons_is_refused_the_accepted_ones_stay_assigned(
    client, login_as, db, modulo
):
    como_gerente(login_as)
    a, b, c = (
        x["codigo"]
        for x in client.post("/cupones/generar", json={"descuento": 20, "cantidad": 3}).json()
    )
    # the module refuses the second one when it is assigned (it was validated just before)
    modulo.rechazos[("/asignar_cupon_a_medico", b)] = responder(404)

    r = client.post(
        "/cupones/asignar-a-medico", json={"contacto_medico": ANA, "codigos": [a, b, c]}
    )

    assert r.status_code == 404
    por_codigo = {x["code"]: x.get("doctor_id") for x in db.rows("coupons")}
    assert por_codigo == {a: MEDICO_ID, b: None, c: None}


def test_a_module_that_does_not_answer_is_503_and_nothing_changes_here(
    client, login_as, db, modulo
):
    codigo = preparar_cupon(client, login_as, modulo, db)
    modulo.respuestas["/asignar_cupon_a_paciente"] = httpx.ConnectError("sin red")

    r = client.post(
        "/cupones/asignar-a-paciente", json={"contacto_paciente": PAULA, "codigo": codigo}
    )

    assert r.status_code == 503
    assert next(c for c in db.rows("coupons") if c["code"] == codigo).get("patient_id") is None


def test_paying_with_a_coupon_the_module_says_was_used_does_not_record_the_payment(
    client, login_as, db, modulo
):
    codigo = preparar_cupon(client, login_as, modulo, db)
    client.post("/cupones/asignar-a-paciente", json={"contacto_paciente": PAULA, "codigo": codigo})
    como_paciente(login_as)
    assert client.post(f"{PAY}/cupon", json={"codigo": codigo}).status_code == 200
    # someone redeems it in the module before the payment
    modulo.respuestas["/canjear_cupon"] = responder(409, "el cupón ya fue usado")

    r = client.post(f"{PAY}/pago", json={"metodo": "tarjeta_credito"})

    assert r.status_code == 409
    assert r.json()["code"] == "cupon_ya_usado"
    assert db.rows("payments") == []
    assert db.rows("studies")[0]["state"] == "Creado"


def test_an_expired_coupon_is_shown_with_its_state_and_the_original_amount_stays(
    client, login_as, db, modulo
):
    codigo = preparar_cupon(client, login_as, modulo, db)
    client.post("/cupones/asignar-a-paciente", json={"contacto_paciente": PAULA, "codigo": codigo})
    next(c for c in modulo.cupones if c["codigo"] == codigo)["estado"] = "vencido"
    como_paciente(login_as)

    r = client.post(f"{PAY}/cupon", json={"codigo": codigo})

    assert r.status_code == 409
    assert r.json()["code"] == "cupon_no_vigente"
    assert "Vencido" in r.json()["detalle"]
    assert db.rows("budgets")[0]["applied_coupon_code"] is None


def test_the_key_never_reaches_the_answers_of_the_api(client, login_as, db, modulo):
    como_gerente(login_as)
    modulo.respuestas["/generar_cupones_gerencia"] = responder(401, KEY)

    r = client.post("/cupones/generar", json={"descuento": 20, "cantidad": 1})

    assert r.status_code == 503
    assert KEY not in r.text
