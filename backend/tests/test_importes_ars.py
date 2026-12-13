"""The amounts in ARS (`importe_ars`, `total_pagado_ars`): what the screens show next to the USD.

The study costs USD 500 and 1 USD is ARS 1000, so the charge is ARS 500,000. With installments the
patient pays more (Mercado Pago adds the financing): the total is the installments times their value.
"""

from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app.core.config import get_settings
from app.core.enums import Rol
from app.integrations import cupones as integracion_cupones
from app.integrations.avisos import obtener_avisos
from app.integrations.cupones import CuponesSimulador, obtener_cupones
from app.integrations.mercadopago import obtener_mercadopago
from app.main import app
from app.modules.cupones.repositorio import Cupon
from app.modules.cupones.repositorio import obtener_repositorio as obtener_repositorio_cupones
from app.modules.cupones.repositorio_memoria import RepositorioCuponesEnMemoria
from app.modules.presupuesto_pago.importes import convertir_a_ars, total_pagado_ars
from app.modules.presupuesto_pago.mercadopago import MercadoPagoConfig
from app.modules.presupuesto_pago.repositorio import obtener_repositorio
from app.modules.presupuesto_pago.repositorio_memoria import RepositorioEstudiosEnMemoria
from app.modules.presupuesto_pago.router import obtener_config_mercadopago
from tests.fakes import AvisosEspia, MercadoPagoFalso

LUCIA = "lucia.fernandez@example.com"
RATE = Decimal("1000")
PAY = "/presupuesto_pago/mis-estudios"
CONFIRM = "/presupuesto_pago/pago-mercadopago/confirmar"


@pytest.fixture
def entorno(login_as, monkeypatch):
    monkeypatch.setenv("MERCADOPAGO_USD_RATE", str(RATE))
    get_settings.cache_clear()
    integracion_cupones.reiniciar_simulador()
    estudios = RepositorioEstudiosEnMemoria()
    estudios.guardar_presupuesto(1, 500, datetime.now(UTC))
    cupones = RepositorioCuponesEnMemoria()
    CuponesSimulador().obtener_cupones(20, 1)
    cupones.guardar_nuevos([Cupon("CUP-0001", 20, "Vigente", datetime.now(UTC), None, LUCIA)])
    mercadopago = MercadoPagoFalso()
    config = MercadoPagoConfig("http://localhost:5173", "ARS", RATE, 6)
    app.dependency_overrides[obtener_repositorio] = lambda: estudios
    app.dependency_overrides[obtener_repositorio_cupones] = lambda: cupones
    app.dependency_overrides[obtener_cupones] = CuponesSimulador
    app.dependency_overrides[obtener_avisos] = lambda: AvisosEspia()
    app.dependency_overrides[obtener_mercadopago] = lambda: mercadopago
    app.dependency_overrides[obtener_config_mercadopago] = lambda: config
    login_as(Rol.PACIENTE, email=LUCIA)
    yield mercadopago
    get_settings.cache_clear()
    integracion_cupones.reiniciar_simulador()


def mis_estudios(client):
    return client.get("/presupuesto_pago/mis-estudios").json()[0]


# --- the helper ---------------------------------------------------------------------------------


def test_the_amount_in_ars_is_the_usd_amount_times_the_rate():
    assert convertir_a_ars(500, RATE) == Decimal("500000.00")


def test_without_installments_the_total_is_the_amount_charged():
    assert total_pagado_ars(500, None, None, RATE) == 500000.0
    assert total_pagado_ars(400, 1, 400000.0, RATE) == 400000.0


def test_with_installments_the_total_is_the_installments_times_their_value():
    assert total_pagado_ars(500, 6, 110116.67, RATE) == 660700.02


# --- the screens' data --------------------------------------------------------------------------


def test_before_paying_the_study_and_the_conditions_have_the_amount_in_ars(client, entorno):
    assert mis_estudios(client)["importe_ars"] == 500000.0
    assert mis_estudios(client)["pago"] is None

    condiciones = client.get(f"{PAY}/1/pago-mercadopago").json()

    assert condiciones["importe_original_ars"] == 500000.0
    assert condiciones["importe_ars"] == 500000.0
    assert condiciones["importe"] == 500000.0


def test_applying_a_coupon_shows_both_amounts_in_ars(client, entorno):
    r = client.post(f"{PAY}/1/cupon", json={"codigo": "CUP-0001"})

    assert r.json()["importe_original_ars"] == 500000.0
    assert r.json()["importe_con_descuento_ars"] == 400000.0
    assert client.get(f"{PAY}/1/pago-mercadopago").json()["importe_ars"] == 400000.0


def test_paid_in_one_installment_without_coupon(client, entorno):
    entorno.add_payment(amount="500000.00", installments=1, installment_amount="500000.00")

    r = client.post(CONFIRM, json={"payment_id": "1001"}).json()

    assert (r["importe_ars"], r["total_pagado_ars"]) == (500000.0, 500000.0)
    assert r["cuotas"] == 1
    assert mis_estudios(client)["pago"]["total_pagado_ars"] == 500000.0


def test_paid_in_six_installments_the_total_includes_the_financing(client, entorno):
    entorno.add_payment(amount="500000.00", installments=6, installment_amount="110116.67")

    r = client.post(CONFIRM, json={"payment_id": "1001"}).json()

    assert r["importe_ars"] == 500000.0
    assert r["cuotas"] == 6
    assert r["valor_cuota"] == 110116.67
    assert r["total_pagado_ars"] == 660700.02
    pago = mis_estudios(client)["pago"]
    assert (pago["importe_ars"], pago["cuotas"], pago["total_pagado_ars"]) == (
        500000.0,
        6,
        660700.02,
    )


def test_paid_with_a_coupon_the_amount_is_the_discounted_one(client, entorno):
    client.post(f"{PAY}/1/cupon", json={"codigo": "CUP-0001"})
    entorno.add_payment(amount="400000.00", installments=1, installment_amount="400000.00")

    r = client.post(CONFIRM, json={"payment_id": "1001"}).json()

    assert (r["importe_original_ars"], r["importe_ars"], r["total_pagado_ars"]) == (
        500000.0,
        400000.0,
        400000.0,
    )
    assert mis_estudios(client)["pago"]["cupon"] == "CUP-0001"


def test_the_simulated_payment_and_the_financial_record_have_the_amount_in_ars(
    client, entorno, login_as
):
    r = client.post(f"{PAY}/1/pago", json={"metodo": "transferencia"}).json()

    assert (r["importe_ars"], r["total_pagado_ars"]) == (500000.0, 500000.0)
    assert mis_estudios(client)["pago"]["metodo"] == "transferencia"

    login_as(Rol.ADMINISTRATIVO_LABORATORIO)
    asiento = client.get("/presupuesto_pago/registro-financiero").json()[0]
    assert (asiento["importe_ars"], asiento["total_pagado_ars"]) == (500000.0, 500000.0)
