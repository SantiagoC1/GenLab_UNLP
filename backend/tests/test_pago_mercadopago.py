"""Payment of a study through Mercado Pago: the charge and the confirmation when the patient comes back.

Memory repositories and a fake Mercado Pago. The installments are chosen and managed by Mercado
Pago: the platform receives one payment, approved or not.
"""

from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import Mock

import pytest

from app.core.enums import EstadoEstudio, Rol
from app.integrations import cupones as integracion_cupones
from app.integrations.avisos import AvisosSimulador, obtener_avisos
from app.integrations.cupones import CuponesSimulador, obtener_cupones
from app.integrations.mercadopago import obtener_mercadopago
from app.main import app
from app.modules.avisos.repositorio import Destinatario
from app.modules.avisos.repositorio_memoria import (
    RepositorioAvisosEnMemoria,
)
from app.modules.avisos.servicio import (
    PersistentStudyNotifications,
    ServicioAvisos,
)
from app.modules.cupones.repositorio import Cupon
from app.modules.cupones.repositorio import obtener_repositorio as obtener_repositorio_cupones
from app.modules.cupones.repositorio_memoria import RepositorioCuponesEnMemoria
from app.modules.presupuesto_pago.mercadopago import MercadoPagoConfig
from app.modules.presupuesto_pago.repositorio import obtener_repositorio
from app.modules.presupuesto_pago.repositorio_memoria import RepositorioEstudiosEnMemoria
from app.modules.presupuesto_pago.router import obtener_config_mercadopago
from tests.fakes import AvisosEspia, MercadoPagoFalso

LUCIA = "lucia.fernandez@example.com"
# 1 USD is 2 units of the currency of the charge: the converted amount is easy to tell.
CONFIG = MercadoPagoConfig(
    frontend_url="http://localhost:5173",
    currency_id="ARS",
    usd_rate=Decimal("2"),
    max_installments=6,
)
PAY = "/presupuesto_pago/mis-estudios"
CONFIRM = "/presupuesto_pago/pago-mercadopago/confirmar"


@pytest.fixture
def entorno(login_as):
    """Lucía has a 500 USD budget (study 1) and the coupon CUP-0001 (20%) from her doctor."""
    integracion_cupones.reiniciar_simulador()
    estudios = RepositorioEstudiosEnMemoria()
    estudios.guardar_presupuesto(1, 500, datetime.now(UTC))
    estudios.guardar_presupuesto(2, 590, datetime.now(UTC))
    cupones = RepositorioCuponesEnMemoria()
    CuponesSimulador().obtener_cupones(20, 1)
    cupones.guardar_nuevos([Cupon("CUP-0001", 20, "Vigente", datetime.now(UTC), None, LUCIA)])
    avisos = AvisosEspia()
    mercadopago = MercadoPagoFalso()
    app.dependency_overrides[obtener_repositorio] = lambda: estudios
    app.dependency_overrides[obtener_repositorio_cupones] = lambda: cupones
    app.dependency_overrides[obtener_cupones] = CuponesSimulador
    app.dependency_overrides[obtener_avisos] = lambda: avisos
    app.dependency_overrides[obtener_mercadopago] = lambda: mercadopago
    app.dependency_overrides[obtener_config_mercadopago] = lambda: CONFIG
    login_as(Rol.PACIENTE, email=LUCIA)
    yield estudios, cupones, avisos, mercadopago
    integracion_cupones.reiniciar_simulador()


def checkout(client, estudio=1):
    return client.post(f"{PAY}/{estudio}/pago-mercadopago")


def confirm(client, payment_id="1001"):
    return client.post(CONFIRM, json={"payment_id": payment_id})


# --- the charge ---------------------------------------------------------------------------------


def test_the_charge_has_the_budget_amount_the_installments_and_the_way_back(client, entorno):
    estudios, _, _, mercadopago = entorno

    r = checkout(client)

    assert r.status_code == 201, r.text
    assert r.json() == {
        "estudio_id": 1,
        "init_point": "https://www.mercadopago.com/checkout/v1/redirect?pref_id=PREF-1",
        "preference_id": "PREF-1",
        "importe_original_usd": 500,
        "importe_usd": 500,
        "importe_original_ars": 1000.0,
        "importe_ars": 1000.0,
        "cupon": None,
        "moneda": "ARS",
        "importe": 1000.0,
        "cuotas_maximas": 6,
    }
    (preference,) = mercadopago.preferences
    assert preference["external_reference"] == "genlab-study-1"
    assert preference["amount"] == Decimal("1000.00")
    assert preference["currency_id"] == "ARS"
    assert preference["max_installments"] == 6
    return_url = "http://localhost:5173/paciente/pago-resultado"
    assert preference["back_urls"] == {
        "success": return_url,
        "pending": return_url,
        "failure": return_url,
    }
    # Creating the charge pays nothing.
    assert estudios.obtener(1).estado == EstadoEstudio.CREADO
    assert estudios.asientos == []


def test_the_charge_uses_the_amount_with_the_coupon_applied(client, entorno):
    _, _, _, mercadopago = entorno
    client.post(f"{PAY}/1/cupon", json={"codigo": "CUP-0001"})

    r = checkout(client)

    assert r.status_code == 201
    assert (r.json()["importe_original_usd"], r.json()["importe_usd"]) == (500, 400)
    assert r.json()["cupon"] == "CUP-0001"
    assert r.json()["importe"] == 800.0
    assert mercadopago.preferences[0]["amount"] == Decimal("800.00")


def test_a_study_that_cannot_be_paid_has_no_charge(client, entorno):
    estudios, _, _, mercadopago = entorno
    estudios.cambiar_estado(1, EstadoEstudio.PAGADO, datetime.now(UTC))

    already_paid = checkout(client)
    other_patient = checkout(client, estudio=3)
    missing = checkout(client, estudio=99)

    assert already_paid.status_code == 409
    assert already_paid.json()["code"] == "estudio_ya_pago"
    assert other_patient.status_code == 404
    assert missing.status_code == 404
    assert mercadopago.preferences == []


def test_a_study_without_budget_has_no_charge(client, entorno):
    # Study 3 (Sofía's) has no budget and belongs to someone else: Lucía only sees 404.
    estudios, _, _, mercadopago = entorno
    estudios.estudios[1].presupuesto_importe_usd = None

    r = checkout(client)

    assert r.status_code == 409
    assert mercadopago.preferences == []


def test_when_mercado_pago_is_down_there_is_no_charge_and_nothing_changes(client, entorno):
    estudios, _, _, mercadopago = entorno
    mercadopago.fail_create = True

    r = checkout(client)

    assert r.status_code == 503
    assert estudios.obtener(1).estado == EstadoEstudio.CREADO


# --- the patient comes back: approved ------------------------------------------------------------


def test_an_approved_payment_is_recorded_with_its_installments_and_the_study_is_paid(
    client, entorno
):
    estudios, _, avisos, mercadopago = entorno
    mercadopago.add_payment("1001", installments=3, installment_amount="333.33")
    avisos.enviados.clear()

    r = confirm(client)

    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["resultado"], body["estado_estudio"], body["estado_mp"]) == (
        "aprobado",
        "Pagado",
        "approved",
    )
    assert (body["importe_original_usd"], body["importe_usd"]) == (500, 500)
    assert (body["cuotas"], body["valor_cuota"], body["moneda"]) == (3, 333.33, "ARS")
    assert body["metodo"] == "mercadopago_credit_card"
    assert body["mp_payment_id"] == "1001"
    assert body["paciente_avisado"] is True

    assert estudios.obtener(1).estado == EstadoEstudio.PAGADO
    (asiento,) = estudios.asientos
    assert (asiento.importe_usd, asiento.metodo, asiento.cupon) == (
        500,
        "mercadopago_credit_card",
        None,
    )
    assert (asiento.cuotas, asiento.valor_cuota, asiento.mp_payment_id) == (3, 333.33, "1001")
    assert "Recibimos el pago" in avisos.para(LUCIA)[0]
    assert mercadopago.queries == ["1001"]


def test_an_approved_payment_with_a_coupon_marks_the_coupon_as_used(client, entorno):
    estudios, cupones, _, mercadopago = entorno
    client.post(f"{PAY}/1/cupon", json={"codigo": "CUP-0001"})
    mercadopago.add_payment("1001", amount="800.00", installments=2, installment_amount="400.00")

    r = confirm(client)

    assert r.status_code == 200, r.text
    assert (r.json()["importe_original_usd"], r.json()["importe_usd"]) == (500, 400)
    assert r.json()["cupon"] == "CUP-0001"
    assert cupones.obtener("CUP-0001").estado == "Usado"
    assert integracion_cupones._EMITIDOS["CUP-0001"]["estado"] == "Usado"
    assert estudios.asientos[0].cupon == "CUP-0001"


def test_without_the_value_of_the_installment_it_is_the_amount_over_the_installments(
    client, entorno
):
    estudios, _, _, mercadopago = entorno
    mercadopago.add_payment("1001", installments=4, installment_amount=None)

    assert confirm(client).status_code == 200

    assert estudios.asientos[0].valor_cuota == 250.0


# --- the patient comes back: pending and rejected ------------------------------------------------


@pytest.mark.parametrize("status", ["pending", "in_process", "authorized", "in_mediation"])
def test_a_pending_payment_records_nothing_as_paid(client, entorno, status):
    estudios, cupones, avisos, mercadopago = entorno
    client.post(f"{PAY}/1/cupon", json={"codigo": "CUP-0001"})
    mercadopago.add_payment(
        "1001", status=status, amount="800.00", detail="pending_waiting_payment"
    )
    avisos.enviados.clear()

    r = confirm(client)

    assert r.status_code == 200
    assert (r.json()["resultado"], r.json()["estado_mp"]) == ("pendiente", status)
    assert r.json()["estado_estudio"] == "Creado"
    assert r.json()["importe_usd"] is None and r.json()["cuotas"] is None
    assert estudios.obtener(1).estado == EstadoEstudio.CREADO
    assert estudios.asientos == []
    assert cupones.obtener("CUP-0001").estado == "Vigente"
    assert avisos.enviados == []


def test_a_pending_payment_that_is_later_approved_is_recorded_then(client, entorno):
    estudios, _, _, mercadopago = entorno
    mercadopago.add_payment("1001", status="pending")
    assert confirm(client).json()["resultado"] == "pendiente"

    mercadopago.add_payment("1001", status="approved")
    r = confirm(client)

    assert r.json()["resultado"] == "aprobado"
    assert len(estudios.asientos) == 1
    assert estudios.obtener(1).estado == EstadoEstudio.PAGADO


@pytest.mark.parametrize("status", ["rejected", "cancelled", "refunded", "charged_back"])
def test_a_rejected_payment_records_nothing_and_the_patient_can_try_again(client, entorno, status):
    estudios, _, _, mercadopago = entorno
    mercadopago.add_payment(
        "1001", status=status, detail="cc_rejected_insufficient_amount", installments=1
    )

    r = confirm(client)

    assert r.status_code == 200
    assert (r.json()["resultado"], r.json()["estado_mp"]) == ("rechazado", status)
    assert r.json()["detalle_mp"] == "cc_rejected_insufficient_amount"
    assert estudios.obtener(1).estado == EstadoEstudio.CREADO
    assert estudios.asientos == []
    # Trying again: a new charge for the same study.
    assert checkout(client).status_code == 201
    assert len(mercadopago.preferences) == 1


# --- confirming the same payment twice -----------------------------------------------------------


def test_confirming_the_same_payment_twice_does_not_repeat_anything(client, entorno):
    estudios, cupones, avisos, mercadopago = entorno
    client.post(f"{PAY}/1/cupon", json={"codigo": "CUP-0001"})
    mercadopago.add_payment("1001", amount="800.00", installments=2, installment_amount="400.00")
    avisos.enviados.clear()

    first = confirm(client)
    second = confirm(client)

    assert first.status_code == second.status_code == 200
    assert second.json()["resultado"] == "aprobado"
    for field in (
        "importe_usd",
        "importe_original_usd",
        "cuotas",
        "valor_cuota",
        "metodo",
        "cupon",
    ):
        assert second.json()[field] == first.json()[field]
    assert second.json()["paciente_avisado"] is False
    assert len(estudios.asientos) == 1
    assert len(avisos.para(LUCIA)) == 1
    history = [(c.desde, c.hacia) for c in estudios.obtener(1).historial]
    assert history.count((EstadoEstudio.CREADO, EstadoEstudio.PAGADO)) == 1
    assert cupones.obtener("CUP-0001").estado == "Usado"


def test_a_payment_recorded_but_with_the_study_still_unpaid_is_completed(client, entorno):
    # It failed between the record and the change of state: confirming again finishes the job.
    estudios, _, _, mercadopago = entorno
    mercadopago.add_payment("1001")
    estudios.registrar_asiento(
        estudios.obtener(1),
        500,
        "mercadopago_credit_card",
        datetime.now(UTC),
        None,
        3,
        333.33,
        "1001",
    )

    r = confirm(client)

    assert r.status_code == 200
    assert r.json()["resultado"] == "aprobado"
    assert estudios.obtener(1).estado == EstadoEstudio.PAGADO
    assert len(estudios.asientos) == 1


def test_two_confirmations_at_once_leave_one_payment(client, entorno, monkeypatch):
    # The other confirmation recorded the payment between the check and the insert.
    estudios, _, _, mercadopago = entorno
    mercadopago.add_payment("1001")
    original = estudios.registrar_asiento

    def lost_the_race(*args, **kwargs):
        original(*args, **kwargs)
        raise RuntimeError("duplicate key value violates unique constraint")

    monkeypatch.setattr(estudios, "registrar_asiento", lost_the_race)

    r = confirm(client)

    assert r.status_code == 200
    assert r.json()["resultado"] == "aprobado"
    assert len(estudios.asientos) == 1


# --- what is not accepted ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("amount", "currency"),
    [("999.00", "ARS"), ("1000.01", "ARS"), ("500.00", "ARS"), ("1000.00", "USD")],
)
def test_a_payment_whose_amount_does_not_match_is_not_recorded(client, entorno, amount, currency):
    estudios, cupones, avisos, mercadopago = entorno
    mercadopago.add_payment("1001", amount=amount, currency=currency)
    avisos.enviados.clear()

    r = confirm(client)

    assert r.status_code == 409
    assert r.json()["code"] == "monto_no_coincide"
    assert estudios.obtener(1).estado == EstadoEstudio.CREADO
    assert estudios.asientos == []
    assert avisos.enviados == []


def test_the_amount_must_match_the_coupon_applied(client, entorno):
    # The coupon lowers the amount to 800: paying the full 1000 is not what was asked.
    estudios, cupones, _, mercadopago = entorno
    client.post(f"{PAY}/1/cupon", json={"codigo": "CUP-0001"})
    mercadopago.add_payment("1001", amount="1000.00")

    r = confirm(client)

    assert r.json()["code"] == "monto_no_coincide"
    assert cupones.obtener("CUP-0001").estado == "Vigente"
    assert estudios.asientos == []


def test_a_payment_of_the_study_of_someone_else_looks_like_a_missing_one(client, entorno):
    estudios, _, _, mercadopago = entorno
    mercadopago.add_payment("1001", reference="genlab-study-3")

    r = confirm(client)

    assert r.status_code == 404
    assert estudios.asientos == []


@pytest.mark.parametrize("reference", [None, "", "study-1", "genlab-study-x", "genlab-study-1-2"])
def test_a_payment_with_a_reference_of_another_system_is_refused(client, entorno, reference):
    mercadopago = entorno[3]
    mercadopago.add_payment("1001", reference=reference)

    r = confirm(client)

    assert r.status_code == 409
    assert r.json()["code"] == "referencia_invalida"
    assert entorno[0].asientos == []


def test_an_unknown_payment_is_a_404(client, entorno):
    r = confirm(client, "777")

    assert r.status_code == 404
    assert r.json()["code"] == "pago_inexistente"


def test_when_mercado_pago_does_not_answer_nothing_is_recorded(client, entorno):
    estudios, _, _, mercadopago = entorno
    mercadopago.add_payment("1001")
    mercadopago.fail_get = True

    r = confirm(client)

    assert r.status_code == 503
    assert estudios.asientos == []
    assert estudios.obtener(1).estado == EstadoEstudio.CREADO


def test_an_approved_payment_for_a_study_that_is_already_paid_is_not_recorded_again(
    client, entorno
):
    estudios, _, _, mercadopago = entorno
    estudios.cambiar_estado(1, EstadoEstudio.PAGADO, datetime.now(UTC))
    mercadopago.add_payment("1001")

    r = confirm(client)

    assert r.status_code == 409
    assert r.json()["code"] == "estudio_ya_pago"
    assert estudios.asientos == []


@pytest.mark.parametrize("payment_id", ["", "../x", "1001 OR 1=1", "a" * 65])
def test_the_payment_id_has_to_look_like_one(client, entorno, payment_id):
    assert confirm(client, payment_id).status_code == 422
    assert entorno[3].queries == []


def test_only_the_patient_pays(client, entorno, login_as):
    for rol in (Rol.ADMINISTRATIVO_LABORATORIO, Rol.MEDICO_TRATANTE, Rol.GERENTE_MEDICO):
        login_as(rol, email=LUCIA)
        assert checkout(client).status_code == 403
        assert confirm(client).status_code == 403
    assert entorno[3].preferences == [] and entorno[3].queries == []


def test_the_financial_record_shows_the_installments(client, entorno, login_as):
    entorno[3].add_payment("1001", installments=3, installment_amount="333.33")
    confirm(client)
    login_as(Rol.ADMINISTRATIVO_LABORATORIO)

    r = client.get("/presupuesto_pago/registro-financiero")

    assert r.status_code == 200, r.text
    (asiento,) = r.json()
    assert (asiento["cuotas"], asiento["valor_cuota"], asiento["mp_payment_id"]) == (
        3,
        333.33,
        "1001",
    )


# --- what would be charged, before going to pay ---------------------------------------------------


def test_the_conditions_show_the_amount_and_the_installments_without_creating_a_charge(
    client, entorno
):
    _, _, _, mercadopago = entorno

    r = client.get(f"{PAY}/1/pago-mercadopago")

    assert r.status_code == 200, r.text
    assert r.json() == {
        "estudio_id": 1,
        "importe_original_usd": 500,
        "importe_usd": 500,
        "importe_original_ars": 1000.0,
        "importe_ars": 1000.0,
        "cupon": None,
        "moneda": "ARS",
        "importe": 1000.0,
        "cuotas_maximas": 6,
    }
    assert mercadopago.preferences == []


def test_the_conditions_use_the_coupon_applied_and_refuse_a_study_that_cannot_be_paid(
    client, entorno
):
    estudios = entorno[0]
    client.post(f"{PAY}/1/cupon", json={"codigo": "CUP-0001"})

    with_coupon = client.get(f"{PAY}/1/pago-mercadopago").json()
    assert (with_coupon["importe_usd"], with_coupon["importe"]) == (400, 800.0)
    assert with_coupon["cupon"] == "CUP-0001"

    estudios.cambiar_estado(1, EstadoEstudio.PAGADO, datetime.now(UTC))
    assert client.get(f"{PAY}/1/pago-mercadopago").status_code == 409
    assert client.get(f"{PAY}/3/pago-mercadopago").status_code == 404


# --- "Ya pagué": the payment is searched by the reference of the study -------------------------


def check(client, estudio=1):
    return client.post(f"{PAY}/{estudio}/pago-mercadopago/consultar")


def test_checking_finds_the_approved_payment_and_records_it_like_the_confirmation(client, entorno):
    estudios, _, avisos, mercadopago = entorno
    mercadopago.add_payment("1001", installments=3, installment_amount="333.33")
    avisos.enviados.clear()

    r = check(client)

    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["resultado"], body["estado_estudio"], body["estado_mp"]) == (
        "aprobado",
        "Pagado",
        "approved",
    )
    assert (body["cuotas"], body["valor_cuota"], body["moneda"]) == (3, 333.33, "ARS")
    assert body["mp_payment_id"] == "1001"
    assert estudios.obtener(1).estado == EstadoEstudio.PAGADO
    (asiento,) = estudios.asientos
    assert (asiento.cuotas, asiento.valor_cuota, asiento.mp_payment_id) == (3, 333.33, "1001")
    assert mercadopago.searches == ["genlab-study-1"]
    assert len(avisos.para(LUCIA)) == 1


def test_checking_with_a_coupon_marks_it_used(client, entorno):
    _, cupones, _, mercadopago = entorno
    client.post(f"{PAY}/1/cupon", json={"codigo": "CUP-0001"})
    mercadopago.add_payment("1001", amount="800.00", installments=1, installment_amount=None)

    assert check(client).json()["resultado"] == "aprobado"
    assert cupones.obtener("CUP-0001").estado == "Usado"


def test_checking_uses_the_most_recent_payment(client, entorno):
    estudios, _, _, mercadopago = entorno
    mercadopago.add_payment("1001", status="rejected")
    mercadopago.add_payment("1002", status="approved")

    body = check(client).json()

    assert (body["resultado"], body["mp_payment_id"]) == ("aprobado", "1002")
    assert estudios.obtener(1).estado == EstadoEstudio.PAGADO


@pytest.mark.parametrize("status", ["pending", "in_process"])
def test_checking_a_pending_payment_records_nothing(client, entorno, status):
    estudios, _, _, mercadopago = entorno
    mercadopago.add_payment("1001", status=status)

    body = check(client).json()

    assert (body["resultado"], body["estado_mp"]) == ("pendiente", status)
    assert estudios.asientos == []
    assert estudios.obtener(1).estado == EstadoEstudio.CREADO


@pytest.mark.parametrize("status", ["rejected", "cancelled"])
def test_checking_a_rejected_payment_records_nothing_and_the_patient_can_try_again(
    client, entorno, status
):
    estudios, _, _, mercadopago = entorno
    mercadopago.add_payment("1001", status=status, detail="cc_rejected_insufficient_amount")

    body = check(client).json()

    assert body["resultado"] == "rechazado"
    assert body["detalle_mp"] == "cc_rejected_insufficient_amount"
    assert estudios.asientos == []
    assert checkout(client).status_code == 201


def test_checking_without_a_payment_yet_is_not_an_error(client, entorno):
    estudios, _, avisos, mercadopago = entorno
    mercadopago.add_payment("2001", reference="genlab-study-2")  # a payment of another study
    avisos.enviados.clear()

    r = check(client)

    assert r.status_code == 200
    body = r.json()
    assert (body["resultado"], body["estudio_id"], body["estado_estudio"]) == (
        "sin_pago",
        1,
        "Creado",
    )
    assert estudios.asientos == [] and avisos.enviados == []


def test_checking_twice_does_not_repeat_anything(client, entorno):
    estudios, _, avisos, mercadopago = entorno
    mercadopago.add_payment("1001")
    avisos.enviados.clear()

    first, second = check(client), check(client)

    assert first.json()["resultado"] == second.json()["resultado"] == "aprobado"
    assert second.json()["paciente_avisado"] is False
    assert len(estudios.asientos) == 1 and len(avisos.para(LUCIA)) == 1


def test_checking_after_the_confirmation_does_not_repeat_it_either(client, entorno):
    estudios, _, _, mercadopago = entorno
    mercadopago.add_payment("1001")
    confirm(client)

    assert check(client).json()["resultado"] == "aprobado"
    assert len(estudios.asientos) == 1


@pytest.mark.parametrize("amount,currency", [("999.00", "ARS"), ("1000.00", "USD")])
def test_checking_a_payment_with_another_amount_or_currency_records_nothing(
    client, entorno, amount, currency
):
    estudios, _, _, mercadopago = entorno
    mercadopago.add_payment("1001", amount=amount, currency=currency)

    r = check(client)

    assert r.status_code == 409
    assert r.json()["code"] == "monto_no_coincide"
    assert estudios.asientos == []


def test_checking_the_study_of_someone_else_looks_like_a_missing_one(client, entorno):
    estudios, _, _, mercadopago = entorno
    mercadopago.add_payment("1001", reference="genlab-study-3")

    r = check(client, estudio=3)

    assert r.status_code == 404
    assert estudios.asientos == []
    assert mercadopago.searches == []  # not even asked to Mercado Pago


def test_checking_a_study_that_does_not_exist_is_a_404(client, entorno):
    assert check(client, estudio=999).status_code == 404


def test_when_mercado_pago_is_down_checking_records_nothing(client, entorno):
    estudios, _, _, mercadopago = entorno
    mercadopago.add_payment("1001")
    mercadopago.fail_search = True

    r = check(client)

    assert r.status_code == 503
    assert estudios.asientos == []
    assert estudios.obtener(1).estado == EstadoEstudio.CREADO


def test_only_the_patient_can_check(client, entorno, login_as):
    for rol in (Rol.ADMINISTRATIVO_LABORATORIO, Rol.MEDICO_TRATANTE, Rol.GERENTE_MEDICO):
        login_as(rol, email=LUCIA)
        assert check(client).status_code == 403
    assert entorno[3].searches == []


# --- Persistent study notifications ---------------------------------------------------------


@pytest.fixture
def persistent_mp_notifications(entorno):
    studies, coupons, _, mercado_pago = entorno

    recipient = Destinatario(
        id="patient-1",
        email=LUCIA,
        rol=Rol.PACIENTE,
        bloqueado=False,
    )

    repository = RepositorioAvisosEnMemoria(
        usuarios=[recipient],
    )

    integration = AvisosSimulador()

    service = ServicioAvisos(
        repositorio=repository,
        integracion=integration,
    )

    adapter = PersistentStudyNotifications(service)

    app.dependency_overrides[obtener_avisos] = lambda: adapter

    return studies, coupons, mercado_pago, repository, integration


def test_approved_mp_payment_creates_persistent_notifications(
    client,
    persistent_mp_notifications,
):
    studies, _, mercado_pago, repository, _ = persistent_mp_notifications

    mercado_pago.add_payment("1001")

    response = confirm(client)

    assert response.status_code == 200
    assert response.json()["resultado"] == "aprobado"
    assert response.json()["paciente_avisado"] is True

    assert studies.obtener(1).estado == EstadoEstudio.PAGADO
    assert len(studies.asientos) == 1

    notifications = repository.listar_notificaciones("patient-1")

    assert len(notifications) == 1

    notification = notifications[0]

    assert notification.usuario_id == "patient-1"
    assert notification.estudio_id == 1
    assert notification.leida is False
    assert "USD 500" in notification.mensaje
    assert "turno" in notification.mensaje

    delivery = repository.obtener_envio_por_clave("genlab-mp-payment-1001-patient-1")

    assert delivery is not None
    assert delivery.notificacion_id == notification.id
    assert delivery.destinatario == LUCIA
    assert delivery.aviso_externo_id is not None
    assert delivery.estado == "pendiente"


def test_repeated_mp_confirmation_does_not_duplicate_notifications(
    client,
    persistent_mp_notifications,
):
    studies, _, mercado_pago, repository, integration = persistent_mp_notifications

    integration.crear_aviso = Mock(wraps=integration.crear_aviso)

    mercado_pago.add_payment("1001")

    first = confirm(client)
    second = confirm(client)

    assert first.status_code == second.status_code == 200
    assert first.json()["paciente_avisado"] is True
    assert second.json()["paciente_avisado"] is False

    assert len(studies.asientos) == 1
    assert len(repository.listar_notificaciones("patient-1")) == 1
    assert len(repository.envios) == 1

    integration.crear_aviso.assert_called_once()


def test_mp_payment_lookup_uses_the_same_notification_mechanism(
    client,
    persistent_mp_notifications,
):
    studies, _, mercado_pago, repository, integration = persistent_mp_notifications

    integration.crear_aviso = Mock(wraps=integration.crear_aviso)

    mercado_pago.add_payment("1001")

    first = check(client)
    second = confirm(client)
    third = check(client)

    assert first.status_code == 200
    assert first.json()["resultado"] == "aprobado"
    assert first.json()["paciente_avisado"] is True

    assert second.status_code == third.status_code == 200
    assert second.json()["paciente_avisado"] is False
    assert third.json()["paciente_avisado"] is False

    assert len(studies.asientos) == 1
    assert len(repository.listar_notificaciones("patient-1")) == 1
    assert len(repository.envios) == 1

    assert repository.obtener_envio_por_clave("genlab-mp-payment-1001-patient-1") is not None

    integration.crear_aviso.assert_called_once()


@pytest.mark.parametrize(
    "status",
    [
        "pending",
        "in_process",
        "authorized",
        "in_mediation",
        "rejected",
        "cancelled",
        "refunded",
        "charged_back",
    ],
)
def test_unapproved_mp_payments_create_no_notifications(
    client,
    persistent_mp_notifications,
    status,
):
    studies, _, mercado_pago, repository, integration = persistent_mp_notifications

    integration.crear_aviso = Mock(wraps=integration.crear_aviso)

    mercado_pago.add_payment("1001", status=status)

    response = confirm(client)

    assert response.status_code == 200
    assert response.json()["resultado"] in (
        "pendiente",
        "rechazado",
    )

    assert studies.obtener(1).estado == EstadoEstudio.CREADO
    assert studies.asientos == []

    assert repository.listar_notificaciones("patient-1") == []
    assert repository.envios == {}

    integration.crear_aviso.assert_not_called()


def test_mp_payment_notifies_only_when_it_becomes_approved(
    client,
    persistent_mp_notifications,
):
    studies, _, mercado_pago, repository, integration = persistent_mp_notifications

    integration.crear_aviso = Mock(wraps=integration.crear_aviso)

    mercado_pago.add_payment("1001", status="pending")

    pending = confirm(client)

    assert pending.json()["resultado"] == "pendiente"
    assert repository.listar_notificaciones("patient-1") == []
    assert repository.envios == {}

    integration.crear_aviso.assert_not_called()

    mercado_pago.add_payment("1001", status="approved")

    approved = confirm(client)

    assert approved.json()["resultado"] == "aprobado"
    assert approved.json()["paciente_avisado"] is True

    assert studies.obtener(1).estado == EstadoEstudio.PAGADO
    assert len(studies.asientos) == 1
    assert len(repository.listar_notificaciones("patient-1")) == 1
    assert len(repository.envios) == 1

    integration.crear_aviso.assert_called_once()


def test_mp_payment_with_invalid_amount_creates_no_notifications(
    client,
    persistent_mp_notifications,
):
    studies, _, mercado_pago, repository, integration = persistent_mp_notifications

    integration.crear_aviso = Mock(wraps=integration.crear_aviso)

    mercado_pago.add_payment("1001", amount="999.00")

    response = confirm(client)

    assert response.status_code == 409
    assert response.json()["code"] == "monto_no_coincide"

    assert studies.asientos == []
    assert repository.listar_notificaciones("patient-1") == []
    assert repository.envios == {}

    integration.crear_aviso.assert_not_called()


def test_mp_payment_for_another_patient_creates_no_notifications(
    client,
    persistent_mp_notifications,
):
    studies, _, mercado_pago, repository, integration = persistent_mp_notifications

    integration.crear_aviso = Mock(wraps=integration.crear_aviso)

    mercado_pago.add_payment(
        "1001",
        reference="genlab-study-3",
    )

    response = confirm(client)

    assert response.status_code == 404
    assert studies.asientos == []

    assert repository.listar_notificaciones("patient-1") == []
    assert repository.envios == {}

    integration.crear_aviso.assert_not_called()


def test_mp_payment_survives_external_notification_failure(
    client,
    persistent_mp_notifications,
):
    studies, _, mercado_pago, repository, integration = persistent_mp_notifications

    integration.crear_aviso = Mock(
        side_effect=ConnectionError("External notification service unavailable.")
    )

    mercado_pago.add_payment("1001")

    response = confirm(client)

    assert response.status_code == 200
    assert response.json()["resultado"] == "aprobado"
    assert response.json()["paciente_avisado"] is False

    assert studies.obtener(1).estado == EstadoEstudio.PAGADO
    assert len(studies.asientos) == 1

    assert len(repository.listar_notificaciones("patient-1")) == 1

    integration.crear_aviso.assert_called_once()


def test_creating_mp_checkout_does_not_create_notifications(
    client,
    persistent_mp_notifications,
):
    studies, _, _, repository, integration = persistent_mp_notifications

    integration.crear_aviso = Mock(wraps=integration.crear_aviso)

    response = checkout(client)

    assert response.status_code == 201

    assert studies.obtener(1).estado == EstadoEstudio.CREADO
    assert studies.asientos == []

    assert repository.listar_notificaciones("patient-1") == []
    assert repository.envios == {}

    integration.crear_aviso.assert_not_called()


def test_mp_payment_notification_uses_the_discounted_amount(
    client,
    persistent_mp_notifications,
):
    studies, coupons, mercado_pago, repository, _ = persistent_mp_notifications

    applied = client.post(
        f"{PAY}/1/cupon",
        json={"codigo": "CUP-0001"},
    )

    assert applied.status_code == 200

    mercado_pago.add_payment(
        "1001",
        amount="800.00",
        installments=2,
        installment_amount="400.00",
    )

    response = confirm(client)

    assert response.status_code == 200
    assert response.json()["importe_usd"] == 400
    assert response.json()["paciente_avisado"] is True

    assert coupons.obtener("CUP-0001").estado == "Usado"
    assert studies.asientos[0].importe_usd == 400

    notifications = repository.listar_notificaciones("patient-1")

    assert len(notifications) == 1
    assert "USD 400" in notifications[0].mensaje
    assert "USD 500" not in notifications[0].mensaje


def test_a_confirmed_payment_is_audited_with_its_id_amount_and_currency_only(
    client, entorno, audit_entries
):
    _, _, _, mercadopago = entorno
    mercadopago.add_payment("1001", installments=3, installment_amount="333.33")

    confirm(client)

    (entrada,) = audit_entries
    assert (entrada["entity"], entrada["entity_id"], entrada["action"]) == ("estudio", "1", "alta")
    assert entrada["changed_by"] == "u-sesion"
    assert entrada["details"] == {
        "cambio": "pago",
        "payment_id": "1001",
        "importe": "1000.00",
        "moneda": "ARS",
    }


def test_confirming_the_same_payment_again_is_audited_once(client, entorno, audit_entries):
    _, _, _, mercadopago = entorno
    mercadopago.add_payment("1001")

    confirm(client)
    confirm(client)

    assert len(audit_entries) == 1


def test_a_payment_that_is_not_approved_is_not_audited(client, entorno, audit_entries):
    _, _, _, mercadopago = entorno
    mercadopago.add_payment("1001", status="pending")

    confirm(client)

    assert audit_entries == []
