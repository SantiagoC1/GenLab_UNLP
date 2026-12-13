"""A patient only reaches their own studies: with the id of someone else's study every endpoint
answers 404 (the same as a missing one) and nothing of that study changes."""

from datetime import datetime

import pytest

from app.core.enums import EstadoEstudio, Rol
from app.integrations import cupones as integracion_cupones
from app.integrations.avisos import obtener_avisos
from app.integrations.cupones import CuponesSimulador, obtener_cupones
from app.integrations.mercadopago import obtener_mercadopago
from app.integrations.obras_sociales import obtener_obras_sociales
from app.main import app
from app.modules.cupones.repositorio import Cupon
from app.modules.cupones.repositorio import obtener_repositorio as obtener_repositorio_cupones
from app.modules.cupones.repositorio_memoria import RepositorioCuponesEnMemoria
from app.modules.presupuesto_pago.mercadopago import MercadoPagoConfig
from app.modules.presupuesto_pago.repositorio import obtener_repositorio
from app.modules.presupuesto_pago.repositorio_memoria import RepositorioEstudiosEnMemoria
from app.modules.presupuesto_pago.router import obtener_config_mercadopago
from app.modules.turnos import reglas
from app.modules.turnos.reglas import ARG
from app.modules.turnos.repositorio import Recordatorio
from app.modules.turnos.repositorio import obtener_repositorio as obtener_repositorio_turnos
from app.modules.turnos.repositorio_memoria import RepositorioTurnosEnMemoria
from tests.fakes import AvisosEspia, MercadoPagoFalso, ObrasSocialesFalsa

LUCIA = "lucia.fernandez@example.com"
SOFIA = "sofia.ramirez@example.com"
AHORA = datetime(2026, 11, 2, 10, 7, tzinfo=ARG)
PDF = {"Content-Type": "application/pdf"}
# The study that is not Lucía's: it is Sofía's, and it has a budget, a coupon and an appointment.
AJENO = 3
# A PDF as the platform prints the coupons: the code comes after the label "Código:".
CUPON_PDF = b"%PDF-1.4 C\xf3digo: CUP-0001"
PROPIO = 1


@pytest.fixture
def entorno(login_as):
    integracion_cupones.reiniciar_simulador()
    estudios = RepositorioEstudiosEnMemoria()
    estudios.guardar_presupuesto(PROPIO, 500, AHORA)
    estudios.guardar_presupuesto(AJENO, 500, AHORA)
    turnos = RepositorioTurnosEnMemoria()
    CuponesSimulador().obtener_cupones(20, 1)
    cupones = RepositorioCuponesEnMemoria()
    cupones.guardar_nuevos([Cupon("CUP-0001", 20, "Vigente", AHORA, None, SOFIA)])
    mercadopago = MercadoPagoFalso()
    mercadopago.add_payment("9001", reference=f"genlab-study-{AJENO}", amount="500.00")
    config = MercadoPagoConfig("http://localhost:5173", "ARS", 1, 6)
    app.dependency_overrides[obtener_repositorio] = lambda: estudios
    app.dependency_overrides[obtener_repositorio_turnos] = lambda: turnos
    app.dependency_overrides[obtener_repositorio_cupones] = lambda: cupones
    app.dependency_overrides[obtener_cupones] = CuponesSimulador
    app.dependency_overrides[obtener_avisos] = AvisosEspia
    app.dependency_overrides[obtener_obras_sociales] = ObrasSocialesFalsa
    app.dependency_overrides[obtener_mercadopago] = lambda: mercadopago
    app.dependency_overrides[obtener_config_mercadopago] = lambda: config
    app.dependency_overrides[reglas.ahora] = lambda: AHORA
    # Sofía's study is paid and has an appointment, so documents and cancelling exist for it.
    estudios.cambiar_estado(AJENO, EstadoEstudio.PAGADO, AHORA)
    turno = turnos.crear_turno(
        AJENO, 1, datetime(2026, 11, 4, 9, 0, tzinfo=ARG), AHORA, Recordatorio(AHORA)
    )
    login_as(Rol.PACIENTE, email=LUCIA)
    yield estudios, turnos, mercadopago, turno
    integracion_cupones.reiniciar_simulador()


def casos(turno_id: int):
    base = "/presupuesto_pago/mis-estudios"
    return [
        ("post", f"{base}/{AJENO}/cobertura", {"json": {"obra_social_id": "os-osde"}}),
        ("post", f"{base}/{AJENO}/pago", {"json": {"metodo": "transferencia"}}),
        ("get", f"{base}/{AJENO}/pago-mercadopago", {}),
        ("post", f"{base}/{AJENO}/pago-mercadopago", {}),
        ("post", f"{base}/{AJENO}/pago-mercadopago/consultar", {}),
        ("post", "/presupuesto_pago/pago-mercadopago/confirmar", {"json": {"payment_id": "9001"}}),
        ("post", f"{base}/{AJENO}/cupon", {"json": {"codigo": "CUP-0001"}}),
        ("post", f"{base}/{AJENO}/cupon-pdf", {"content": CUPON_PDF, "headers": PDF}),
        ("delete", f"{base}/{AJENO}/cupon", {}),
        ("post", f"{base}/{AJENO}/demanda", {"content": b"%PDF-1.4", "headers": PDF}),
        (
            "post",
            "/turnos/reservas",
            {
                "json": {
                    "estudio_id": AJENO,
                    "laboratorio_id": 1,
                    "inicio": datetime(2026, 11, 5, 9, 0, tzinfo=ARG).isoformat(),
                }
            },
        ),
        ("post", f"/turnos/{turno_id}/cancelar", {}),
        ("get", f"/turnos/{turno_id}/orden-extraccion", {}),
        ("get", f"/turnos/{turno_id}/consentimiento-informado", {}),
    ]


def test_every_endpoint_refuses_the_study_of_another_patient_and_changes_nothing(client, entorno):
    estudios, turnos, mercadopago, turno = entorno
    ajeno = estudios.obtener(AJENO)
    antes = (ajeno.estado, ajeno.cobertura, ajeno.cupon_aplicado, len(ajeno.historial))

    for metodo, ruta, extra in casos(turno.id):
        r = getattr(client, metodo)(ruta, **extra)
        assert r.status_code == 404, f"{metodo.upper()} {ruta}: {r.status_code} {r.text}"

    ajeno = estudios.obtener(AJENO)
    assert (ajeno.estado, ajeno.cobertura, ajeno.cupon_aplicado, len(ajeno.historial)) == antes
    assert estudios.asientos == []
    assert mercadopago.preferences == []
    assert turnos.obtener_turno(turno.id).estado == "Programado"


def test_the_coupon_of_another_patient_is_not_downloaded(client, entorno):
    r = client.get("/cupones/CUP-0001/pdf")

    assert r.status_code == 404


def test_the_listings_only_have_the_studies_and_appointments_of_the_patient(client, entorno):
    assert [e["id"] for e in client.get("/presupuesto_pago/mis-estudios").json()] == [PROPIO]
    assert client.get("/turnos/mis-turnos").json() == []
    assert client.get("/turnos/habilitados").json() == []
    assert client.get("/cupones/asignados").json() == []


def test_the_owner_does_reach_the_study_with_the_same_requests(client, entorno, login_as):
    # The 404 above is about the owner, not about the route: Sofía is not told the study is missing.
    login_as(Rol.PACIENTE, email=SOFIA)

    r = client.post("/presupuesto_pago/pago-mercadopago/confirmar", json={"payment_id": "9001"})

    assert r.status_code != 404


def test_the_coupon_of_another_patient_is_not_applied_to_the_own_study(client, entorno):
    r = client.post(f"/presupuesto_pago/mis-estudios/{PROPIO}/cupon", json={"codigo": "CUP-0001"})

    assert r.status_code == 409
    assert r.json()["code"] == "cupon_de_otro_paciente"
    assert entorno[0].obtener(PROPIO).cupon_aplicado is None
