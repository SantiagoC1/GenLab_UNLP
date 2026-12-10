"""The simulated payment exists only with the simulator of Mercado Pago.

With the real Mercado Pago a patient calling the endpoint directly gets a 409 and nothing is marked as
paid. A study that a 100 % coupon leaves at zero has nothing to charge and still closes.
"""

from datetime import UTC, datetime

import pytest

from app.core.config import get_settings
from app.core.enums import EstadoEstudio, Rol
from app.integrations import cupones as integracion_cupones
from app.integrations.avisos import obtener_avisos
from app.integrations.cupones import CuponesSimulador, obtener_cupones
from app.main import app
from app.modules.cupones.repositorio import Cupon
from app.modules.cupones.repositorio import obtener_repositorio as obtener_repositorio_cupones
from app.modules.cupones.repositorio_memoria import RepositorioCuponesEnMemoria
from app.modules.presupuesto_pago.repositorio import obtener_repositorio
from app.modules.presupuesto_pago.repositorio_memoria import RepositorioEstudiosEnMemoria
from tests.fakes import AvisosEspia

LUCIA = "lucia.fernandez@example.com"
PAGO = "/presupuesto_pago/mis-estudios/1/pago"
MODO = "/presupuesto_pago/modo-de-pago"


@pytest.fixture
def estudios(login_as):
    integracion_cupones.reiniciar_simulador()
    repositorio = RepositorioEstudiosEnMemoria()
    repositorio.guardar_presupuesto(1, 500, datetime.now(UTC))
    cupones = RepositorioCuponesEnMemoria()
    CuponesSimulador().obtener_cupones(100, 1)
    cupones.guardar_nuevos([Cupon("CUP-0001", 100, "Vigente", datetime.now(UTC), None, LUCIA)])
    app.dependency_overrides[obtener_repositorio] = lambda: repositorio
    app.dependency_overrides[obtener_repositorio_cupones] = lambda: cupones
    app.dependency_overrides[obtener_cupones] = CuponesSimulador
    app.dependency_overrides[obtener_avisos] = AvisosEspia
    login_as(Rol.PACIENTE, email=LUCIA)
    yield repositorio
    get_settings.cache_clear()
    integracion_cupones.reiniciar_simulador()


def modo(monkeypatch, valor):
    monkeypatch.setenv("INTEGRACION_MERCADOPAGO", valor)
    if valor == "real":
        # Con Mercado Pago real la tasa es obligatoria: el test no puede depender de un .env local.
        monkeypatch.setenv("MERCADOPAGO_USD_RATE", "1000")
    get_settings.cache_clear()


def pagar(client):
    return client.post(PAGO, json={"metodo": "tarjeta_credito"})


def test_in_simulator_mode_the_simulated_payment_is_available_and_works(
    client, estudios, monkeypatch
):
    modo(monkeypatch, "simulador")

    assert client.get(MODO).json() == {"pago_simulado_disponible": True}
    assert pagar(client).status_code == 201
    assert estudios.obtener(1).estado == EstadoEstudio.PAGADO


def test_in_real_mode_the_simulated_payment_is_not_offered(client, estudios, monkeypatch):
    modo(monkeypatch, "real")

    assert client.get(MODO).json() == {"pago_simulado_disponible": False}


def test_in_real_mode_a_patient_calling_the_endpoint_directly_is_refused(
    client, estudios, monkeypatch
):
    modo(monkeypatch, "real")

    r = pagar(client)

    assert r.status_code == 409
    assert r.json()["code"] == "pago_simulado_no_disponible"
    assert "Mercado Pago" in r.json()["detalle"]
    assert estudios.asientos == []
    assert estudios.obtener(1).estado == EstadoEstudio.CREADO


def test_in_real_mode_a_study_left_at_zero_by_a_full_coupon_still_closes(
    client, estudios, monkeypatch
):
    modo(monkeypatch, "real")
    client.post("/presupuesto_pago/mis-estudios/1/cupon", json={"codigo": "CUP-0001"})

    r = pagar(client)

    assert r.status_code == 201
    assert r.json()["importe_usd"] == 0
    assert estudios.obtener(1).estado == EstadoEstudio.PAGADO


def test_only_the_patient_asks_for_the_payment_mode(client, estudios, login_as):
    login_as(Rol.ADMINISTRATIVO_LABORATORIO)

    assert client.get(MODO).status_code == 403
