"""The management dashboard (GET /tablero/...), on the fake Supabase client: no network."""

from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app.core.enums import Rol
from app.main import app
from app.modules.presupuesto_pago.repositorio import CambioEstado, CuponAplicado
from app.modules.presupuesto_pago.repositorio_memoria import RepositorioEstudiosEnMemoria
from app.modules.tablero.router import get_clock
from app.modules.tablero.source_supabase import fetch_all
from tests.fake_supabase import FakeSupabase

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
DAY = 86400
ANA = "11111111-1111-4111-8111-111111111111"
BETO = "22222222-2222-4222-8222-222222222222"
ENDPOINTS = ["tiempos", "cuellos-de-botella", "caja", "retrasos-de-pago", "deudas"]


def at(day: str, hour: int = 10) -> str:
    return f"{day}T{hour:02d}:00:00+00:00"


def study(study_id, patient, state, created, changed):
    return {
        "id": study_id,
        "patient_id": patient,
        "requested_by": "u-doctor",
        "state": state,
        "created_at": at(created),
        "state_changed_at": at(changed),
    }


def step(study_id, from_state, to_state, day):
    return {
        "study_id": study_id,
        "from_state": from_state,
        "to_state": to_state,
        "changed_at": at(day),
    }


def budget(study_id, amount, issued, coupon_pct=None):
    return {
        "study_id": study_id,
        "amount_usd": amount,
        "issued_at": at(issued),
        "applied_coupon_pct": coupon_pct,
    }


def payment(study_id, amount, method, day, coupon=None):
    return {
        "study_id": study_id,
        "amount_usd": amount,
        "method": method,
        "coupon_code": coupon,
        "paid_at": at(day),
    }


@pytest.fixture
def db(monkeypatch):
    fake = FakeSupabase(
        patients=[
            {"id": ANA, "first_name": "Ana", "last_name": "Gómez"},
            {"id": BETO, "first_name": "Beto", "last_name": "Ruiz"},
        ],
        studies=[
            study(1, ANA, "ResultadoDisponible", "2026-10-01", "2026-11-20"),
            study(2, ANA, "EnViajeACorea", "2026-11-01", "2026-11-25"),
            study(3, BETO, "Creado", "2026-11-20", "2026-11-20"),
            study(4, BETO, "Creado", "2026-12-08", "2026-12-08"),
            study(5, ANA, "Creado", "2026-11-25", "2026-12-01"),
            study(6, BETO, "Autorizado", "2026-11-10", "2026-11-10"),
            study(7, BETO, "Autorizado", "2026-12-05", "2026-12-05"),
            study(8, ANA, "Autorizado", "2026-12-09", "2026-12-09"),
        ],
        study_state_history=[
            step(1, None, "Creado", "2026-10-01"),
            step(1, "Creado", "Pagado", "2026-10-03"),
            step(1, "Pagado", "TurnoSacado", "2026-10-05"),
            step(1, "TurnoSacado", "EnViajeACorea", "2026-10-20"),
            step(1, "EnViajeACorea", "ResultadoDisponible", "2026-11-20"),
            step(2, None, "Creado", "2026-11-01"),
            step(2, "Creado", "Pagado", "2026-11-03"),
            step(2, "Pagado", "EnViajeACorea", "2026-11-25"),
            step(3, None, "Creado", "2026-11-20"),
        ],
        budgets=[
            budget(1, 500, "2026-10-01"),
            budget(2, 500, "2026-11-01", 20),
            budget(3, 500, "2026-11-20"),
            budget(4, 800, "2026-12-08", 25),
            budget(5, 500, "2026-11-25"),
        ],
        payments=[
            payment(1, 500, "simulado", "2026-10-03"),
            payment(2, 400, "mercadopago_credit_card", "2026-11-03", "C1"),
            payment(6, 600, "obra_social (OSDE)", "2026-11-10"),
            payment(7, 300, "obra_social (OSDE)", "2026-12-05"),
            payment(8, 200, "obra_social (Swiss Medical)", "2026-12-09"),
        ],
        authorizations=[
            {
                "study_id": 5,
                "insurance_name": "OSDE",
                "status": "Pendiente",
                "chosen_at": at("2026-12-01"),
            },
        ],
    )
    monkeypatch.setattr("app.core.dev_auth.is_enabled", lambda: False)
    monkeypatch.setattr("app.core.supabase_tables.supabase_admin", fake)
    app.dependency_overrides[get_clock] = lambda: NOW
    return fake


@pytest.fixture
def manager(login_as, db):
    login_as(Rol.GERENTE_MEDICO)


def get(client, name, **params):
    return client.get(f"/tablero/{name}", params=params)


# --- permissions -----------------------------------------------------------------------------


@pytest.mark.parametrize("name", ENDPOINTS)
@pytest.mark.parametrize("role", [Rol.GERENTE_MEDICO, Rol.ADMINISTRADOR_GENERAL])
def test_the_medical_manager_and_the_general_administrator_can_read_every_indicator(
    client, login_as, db, name, role
):
    login_as(role)

    assert get(client, name).status_code == 200


@pytest.mark.parametrize("name", ENDPOINTS)
@pytest.mark.parametrize(
    "role",
    [
        Rol.MEDICO_TRATANTE,
        Rol.PACIENTE,
        Rol.ADMINISTRATIVO_LABORATORIO,
        Rol.TRANSPORTISTA,
        Rol.BIOINFORMATICO,
    ],
)
def test_any_other_role_is_forbidden(client, login_as, db, name, role):
    login_as(role)

    assert get(client, name).status_code == 403


# --- times -----------------------------------------------------------------------------------


def test_times_are_the_mean_of_the_finished_stays_by_state_and_by_month(client, manager):
    body = get(client, "tiempos").json()

    assert {s["state"]: (s["mean_seconds"], s["stays"]) for s in body["by_state"]} == {
        "Creado": (2 * DAY, 2),
        "Pagado": (12 * DAY, 2),  # study 1: 2 days, study 2: 22 days
        "TurnoSacado": (15 * DAY, 1),
        "EnViajeACorea": (31 * DAY, 1),
    }
    months = {
        m["month"]: {s["state"]: s["mean_seconds"] for s in m["states"]}
        for m in body["monthly_by_state"]
    }
    assert months == {
        "2026-10": {
            "Creado": 2 * DAY,
            "Pagado": 2 * DAY,
            "TurnoSacado": 15 * DAY,
            "EnViajeACorea": 31 * DAY,
        },
        "2026-11": {"Creado": 2 * DAY, "Pagado": 22 * DAY},
    }


def test_request_to_result_counts_only_the_studies_with_a_result(client, manager):
    body = get(client, "tiempos").json()

    assert body["request_to_result"] == {"mean_seconds": 50 * DAY, "studies": 1}
    assert body["request_to_result_monthly"] == [
        {"month": "2026-11", "mean_seconds": 50 * DAY, "studies": 1}
    ]
    assert any("calendario" in note for note in body["notes"])


def test_times_follow_the_date_range(client, manager):
    body = get(client, "tiempos", desde="2026-11-01").json()

    assert [m["month"] for m in body["monthly_by_state"]] == ["2026-11"]
    assert get(client, "tiempos", desde="2027-01-01").json()["by_state"] == []


# --- bottlenecks -----------------------------------------------------------------------------


def test_the_studies_stuck_today_are_grouped_by_state_and_age(client, manager):
    body = get(client, "cuellos-de-botella").json()

    stuck = {s["state"]: s for s in body["stuck_now"]}
    assert set(stuck) == {"Creado", "Autorizado", "EnViajeACorea"}  # the final state is not stuck
    assert {b["label"]: b["count"] for b in stuck["Creado"]["buckets"]} == {
        "0 a 3 días": 1,
        "4 a 7 días": 0,
        "8 a 14 días": 1,
        "Más de 14 días": 1,
    }
    assert stuck["Creado"]["oldest_days"] == 20
    assert stuck["EnViajeACorea"]["total"] == 1
    assert stuck["EnViajeACorea"]["buckets"][-1] == {"label": "Más de 14 días", "count": 1}
    assert body["without_date"] == 0


def test_the_slowest_states_come_first(client, manager):
    slowest = get(client, "cuellos-de-botella").json()["slowest_states"]

    assert [s["state"] for s in slowest] == ["EnViajeACorea", "TurnoSacado", "Pagado", "Creado"]


# --- cash ------------------------------------------------------------------------------------


def test_cash_is_what_was_collected_by_month_with_the_coupon_discount(client, manager, monkeypatch):
    monkeypatch.setattr("app.modules.tablero.service.usd_rate", lambda: Decimal("1000"))

    body = get(client, "caja").json()

    assert body["monthly"] == [
        {"month": "2026-10", "collected_usd": 500, "discount_usd": 0, "payments": 1},
        {"month": "2026-11", "collected_usd": 400, "discount_usd": 100, "payments": 1},
    ]
    assert (body["collected_usd"], body["discount_usd"]) == (900, 100)
    # The ARS figure is a reference with its own label, never added to the USD.
    assert body["reference_ars"]["amount_ars"] == 900000.0
    assert body["reference_ars"]["usd_rate"] == 1000.0
    assert "tipo de cambio configurado hoy" in body["reference_ars"]["label"]


def test_what_is_invoiced_to_the_obras_sociales_is_apart_from_the_cash(client, manager):
    body = get(client, "caja").json()

    assert body["invoiced_to_insurers"] == [
        {"insurer": "OSDE", "invoiced_usd": 900, "studies": 2},
        {"insurer": "Swiss Medical", "invoiced_usd": 200, "studies": 1},
    ]
    assert body["collected_usd"] == 900  # the obra social entries are not in the cash
    assert any("No se sabe si la obra social pagó" in note for note in body["notes"])


def test_cash_follows_the_date_range(client, manager):
    body = get(client, "caja", hasta="2026-10-31").json()

    assert [m["month"] for m in body["monthly"]] == ["2026-10"]
    assert body["invoiced_to_insurers"] == []
    november = get(client, "caja", desde="2026-11-01", hasta="2026-11-30").json()
    assert november["collected_usd"] == 400
    assert november["invoiced_to_insurers"] == [
        {"insurer": "OSDE", "invoiced_usd": 600, "studies": 1}
    ]


def test_a_range_that_ends_before_it_starts_is_rejected(client, manager):
    r = get(client, "caja", desde="2026-12-01", hasta="2026-11-01")

    assert r.status_code == 422
    assert r.json()["code"] == "rango_invalido"


# --- payment delays and debts ----------------------------------------------------------------


def test_payment_delays_use_seven_days_by_default(client, manager):
    body = get(client, "retrasos-de-pago").json()

    assert body["threshold_days"] == 7
    assert body["overdue"] == [
        {"study_id": 3, "patient": "Beto Ruiz", "balance_usd": 500, "days_waiting": 20}
    ]
    assert body["overdue_balance_usd"] == 500


def test_the_threshold_of_the_delays_is_a_parameter_and_the_coupon_lowers_the_balance(
    client, manager
):
    body = get(client, "retrasos-de-pago", dias=1).json()

    assert [(o["study_id"], o["balance_usd"], o["days_waiting"]) for o in body["overdue"]] == [
        (3, 500, 20),
        (4, 600, 2),  # 800 with a 25% coupon
    ]
    assert body["overdue_balance_usd"] == 1100


def test_a_study_waiting_for_its_obra_social_is_not_a_payment_delay(client, manager):
    body = get(client, "retrasos-de-pago", dias=0).json()

    assert 5 not in [o["study_id"] for o in body["overdue"]]
    assert body["pending_authorizations"] == [
        {"study_id": 5, "patient": "Ana Gómez", "insurer": "OSDE", "days_waiting": 9}
    ]


def test_a_negative_threshold_is_rejected(client, manager):
    assert get(client, "retrasos-de-pago", dias=-1).status_code == 422


def test_the_debt_by_patient_adds_the_unpaid_studies(client, manager):
    body = get(client, "deudas").json()

    assert body["by_patient"] == [
        {"patient": "Beto Ruiz", "studies": 2, "balance_usd": 1100, "oldest_days": 20}
    ]
    assert body["total_balance_usd"] == 1100
    assert body["invoiced_to_insurers"][0] == {"insurer": "OSDE", "invoiced_usd": 900, "studies": 2}
    assert any("No se sabe si la obra social pagó" in note for note in body["notes"])


# --- reading ---------------------------------------------------------------------------------


def test_every_table_is_read_page_by_page(db):
    db.tables["payments"] = [
        {"id": i, "study_id": 1, "amount_usd": 1, "method": "simulado", "paid_at": at("2026-10-03")}
        for i in range(1, 2346)
    ]

    rows = fetch_all("payments", "id, study_id")

    assert [r["id"] for r in rows] == list(range(1, 2346))


def test_the_queries_ask_for_explicit_columns_and_never_for_the_court_decision(client, manager, db):
    get(client, "caja")

    assert all(columns != "*" for _table, columns in db.selects)
    assert "demand_pdf" not in db.columns_requested("authorizations")
    assert "email" not in db.columns_requested("patients")


# --- in memory (DEV_AUTH) ----------------------------------------------------------------------


def test_in_memory_the_dashboard_answers_and_shows_what_it_can(client, login_as, monkeypatch):
    repository = RepositorioEstudiosEnMemoria()
    paid = repository.estudios[1]
    paid.presupuesto_importe_usd = 500
    paid.presupuesto_emitido_en = NOW
    paid.cupon_aplicado = CuponAplicado("C1", 20)
    paid.historial.append(CambioEstado(None, paid.estado, NOW))
    repository.registrar_asiento(paid, 400, "simulado", NOW, "C1")
    monkeypatch.setattr("app.core.dev_auth.is_enabled", lambda: True)
    monkeypatch.setattr("app.modules.tablero.source_memory.obtener_repositorio", lambda: repository)
    app.dependency_overrides[get_clock] = lambda: NOW
    login_as(Rol.ADMINISTRADOR_GENERAL)

    times = get(client, "tiempos").json()
    cash = get(client, "caja").json()
    stuck = get(client, "cuellos-de-botella").json()

    assert times["by_state"] == [] and times["request_to_result"]["mean_seconds"] is None
    assert cash["monthly"] == [
        {"month": "2026-12", "collected_usd": 400, "discount_usd": 100, "payments": 1}
    ]
    assert stuck["without_date"] == 2  # the studies that never changed state have no date
    assert [s["state"] for s in stuck["stuck_now"]] == ["Creado"]
