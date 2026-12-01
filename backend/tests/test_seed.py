"""The demo seed (`make seed`) against the fake Supabase client: no real database is touched."""

import re
from types import SimpleNamespace

import pytest

from app.core.enums import EstadoEstudio
from app.integrations import obras_sociales as modulo_obras_sociales
from app.modules.presupuesto_pago.estado import can_transition
from scripts import seed
from tests.fake_supabase import FakeSupabase

JOEL_EMAIL = "joel.martinez@example.com"
JOEL_ID = "u-joel"
OTHER_DOCTOR = "u-otro-medico"
SEED_DOCTOR = "seed.medico@example.com"
SEED_ADMIN = "seed.administrativo@example.com"


class FakeAuthAdmin:
    """Supabase Auth: creating an account gives it an id, deleting it removes its `users` row."""

    def __init__(self, db: "FakeDb"):
        self.db = db
        self.created = 0

    def create_user(self, attributes: dict):
        self.created += 1
        return SimpleNamespace(user=SimpleNamespace(id=f"auth-{self.created}"))

    def delete_user(self, user_id: str) -> None:
        self.db.tables["users"] = [u for u in self.db.rows("users") if u["id"] != user_id]


class FakeDb(FakeSupabase):
    def __init__(self, **tables):
        super().__init__(**tables)
        self.auth = SimpleNamespace(admin=FakeAuthAdmin(self))


@pytest.fixture
def db(monkeypatch) -> FakeDb:
    """A project that already has the labs (block N2), Joel as a patient and an older study."""
    fake = FakeDb(
        users=[
            {"id": JOEL_ID, "email": JOEL_EMAIL, "role": "paciente"},
            {"id": OTHER_DOCTOR, "email": "otro.medico@example.com", "role": "medico_tratante"},
        ],
        patients=[
            {
                "id": "p-joel",
                "account_user_id": JOEL_ID,
                "dni": "30555666",
                "first_name": "Joel",
                "last_name": "Martínez",
                "registered_by": OTHER_DOCTOR,
            }
        ],
        studies=[
            {"id": 1, "patient_id": "p-joel", "requested_by": OTHER_DOCTOR, "state": "Creado"}
        ],
        extraction_labs=[
            {
                "id": n,
                "name": f"Laboratorio {n}",
                "address": "Calle",
                "province": "Córdoba",
                "latitude": -31.4,
                "longitude": -64.1,
            }
            for n in (1, 2)
        ],
    )
    for target in (
        "app.core.supabase_tables.supabase_admin",
        "app.modules.consulta_medica.repository.supabase_admin",
        "app.modules.acceso.repository.supabase_admin",
        "app.modules.acceso.service.supabase_admin",
        "app.database.supabase_admin",
        "scripts.seed.supabase_admin",
    ):
        monkeypatch.setattr(target, fake)
    monkeypatch.setenv("SEED_PASSWORD", "una-clave-de-prueba-1")
    return fake


@pytest.fixture(autouse=True)
def simulador_de_obras_sociales():
    modulo_obras_sociales.reiniciar_simulador()
    yield
    modulo_obras_sociales.reiniciar_simulador()


def user_id(db, email: str) -> str:
    return next(u["id"] for u in db.rows("users") if u["email"] == email)


def seed_studies(db) -> list[dict]:
    doctor = user_id(db, SEED_DOCTOR)
    return [s for s in db.rows("studies") if s["requested_by"] == doctor]


def test_there_is_a_study_in_every_state_of_the_flow(db):
    seed.run()

    assert {s["state"] for s in seed_studies(db)} == {estado.value for estado in EstadoEstudio}


def test_every_transition_went_through_change_study_state_and_is_valid(db):
    seed.run()

    for study in seed_studies(db):
        history = [h for h in db.rows("study_state_history") if h["study_id"] == study["id"]]
        # the creation first, then only valid steps, and the last one is the current state
        assert history[0]["from_state"] is None and history[0]["to_state"] == "Creado"
        previous = "Creado"
        for change in history[1:]:
            assert change["from_state"] == previous
            assert can_transition(
                EstadoEstudio(change["from_state"]), EstadoEstudio(change["to_state"])
            )
            previous = change["to_state"]
        assert previous == study["state"]


def test_the_study_paid_with_mercadopago_has_its_installments_and_no_installment_states(db):
    seed.run()

    payment = next(p for p in db.rows("payments") if p["method"] == "mercadopago_credit_card")
    assert payment["installments"] == 3
    assert payment["installment_amount"] > 0
    assert re.fullmatch(r"SEED-MP-\d+", payment["mp_payment_id"])
    assert payment["coupon_code"] == "CUP-0902"
    # USD 590 with 10% off, before dividing in installments
    assert payment["amount_usd"] == 531
    assert (
        next(s for s in db.rows("studies") if s["id"] == payment["study_id"])["state"] == "Pagado"
    )
    assert next(c for c in db.rows("coupons") if c["code"] == "CUP-0902")["status"] == "Usado"


def test_a_study_has_a_resampling_asked_by_the_administrative_user(db):
    seed.run()

    (resampling,) = db.rows("resamplings")
    assert resampling["requested_by"] == user_id(db, SEED_ADMIN)
    assert resampling["reason"] == "mala_calidad_de_muestra"
    assert resampling["resolved_at"] is None
    study = next(s for s in db.rows("studies") if s["id"] == resampling["study_id"])
    assert study["state"] == "TurnoSacado"
    # the sample of the first appointment is kept and no appointment is waiting
    assert [a["status"] for a in db.rows("appointments") if a["study_id"] == study["id"]] == [
        "Realizado"
    ]
    assert len([s for s in db.rows("samples") if s["study_id"] == study["id"]]) == 1


def test_joel_is_reused_and_gets_the_studies_of_the_walkthrough(db):
    seed.run()

    assert len(db.rows("patients")) == 1 + 7
    joel = [s for s in seed_studies(db) if s["patient_id"] == "p-joel"]
    assert [s["state"] for s in joel] == ["Creado", "Creado", "EnViajeACorea"]
    budgets = {b["study_id"] for b in db.rows("budgets")}
    assert joel[0]["id"] not in budgets and joel[1]["id"] in budgets
    # the third one waits in Korea for the resampling of the walkthrough
    # the coupon of the walkthrough is Vigente and his
    coupon = next(c for c in db.rows("coupons") if c["code"] == "CUP-0901")
    assert (coupon["status"], coupon["patient_id"]) == ("Vigente", "p-joel")
    # the study that was already there is untouched
    assert next(s for s in db.rows("studies") if s["id"] == 1)["state"] == "Creado"


def test_running_it_twice_creates_nothing_new(db):
    seed.run()
    names = ("studies", "patients", "users", "payments", "appointments", "coupons", "budgets")
    first = {name: len(db.rows(name)) for name in names}

    seed.run()

    assert {name: len(db.rows(name)) for name in names} == first


def test_reset_removes_only_the_seed_rows_and_it_loads_again(db):
    seed.run()

    seed.reset()

    assert [s["id"] for s in db.rows("studies")] == [1]
    assert [p["id"] for p in db.rows("patients")] == ["p-joel"]
    assert {u["email"] for u in db.rows("users")} == {JOEL_EMAIL, "otro.medico@example.com"}
    for name in ("coupons", "payments", "appointments", "samples", "resamplings", "budgets"):
        assert db.rows(name) == []

    seed.run()
    assert {s["state"] for s in seed_studies(db)} == {e.value for e in EstadoEstudio}


def test_without_the_extraction_labs_it_stops_and_says_which_block_to_run(db):
    db.tables["extraction_labs"] = []

    with pytest.raises(SystemExit) as stop:
        seed.run()

    assert "MIGRACIÓN N2" in str(stop.value)
    assert [s["id"] for s in db.rows("studies")] == [1]


# --- the coverages go through the services, and the real modules are refused -------------------


def coberturas(db) -> list[dict]:
    return db.rows("authorizations")


def test_the_coverages_are_created_through_the_obras_sociales_module(db):
    seed.run()

    filas = coberturas(db)
    assert len(filas) == 3  # Lucia twice and Sofia once
    for fila in filas:
        # the obra social is kept by the id of the module, with the request and its two URLs
        assert fila["insurance_id"] == "sim-osde"
        assert fila["external_id"].startswith("OS-")
        assert "/simulacion/" in fila["authorize_url"] and "/simulacion/" in fila["reject_url"]
        assert fila.get("registered_by") is not None or fila["status"] == "Pendiente"


def test_the_answers_of_the_obra_social_are_the_ones_of_its_module(db):
    seed.run()

    por_estado = {f["status"]: f for f in coberturas(db)}
    assert set(por_estado) == {"Pendiente", "Autorizado", "Rechazado"}
    autorizada, rechazada, pendiente = (
        por_estado["Autorizado"],
        por_estado["Rechazado"],
        por_estado["Pendiente"],
    )
    # the percentage is the one the module answered (OSDE in the simulator), and the module agrees
    assert autorizada["coverage_pct"] == 80
    solicitud = modulo_obras_sociales.ObrasSocialesSimulador().consultar_estado(
        autorizada["external_id"]
    )
    assert (solicitud.estado, solicitud.porcentaje) == ("autorizada", 80)
    assert rechazada["rejection_reason"] == "La obra social no cubre el estudio."
    assert (
        modulo_obras_sociales.ObrasSocialesSimulador()
        .consultar_estado(rechazada["external_id"])
        .estado
        == "rechazada"
    )
    assert (
        modulo_obras_sociales.ObrasSocialesSimulador()
        .consultar_estado(pendiente["external_id"])
        .estado
        == "pendiente"
    )


def test_the_seed_never_builds_a_real_client_of_the_external_modules(db, monkeypatch):
    def explota(*args, **kwargs):
        raise AssertionError("the seed must not use a real client")

    monkeypatch.setattr("app.integrations.cupones.CuponesReal.__init__", explota)
    monkeypatch.setattr("app.integrations.obras_sociales.ObrasSocialesReal.__init__", explota)

    seed.run()

    assert {s["state"] for s in seed_studies(db)} == {e.value for e in EstadoEstudio}


@pytest.mark.parametrize(
    ("cupones", "obras_sociales", "nombres"),
    [
        ("real", "simulador", ["INTEGRACION_CUPONES"]),
        ("simulador", "real", ["INTEGRACION_OBRAS_SOCIALES"]),
        ("real", "real", ["INTEGRACION_CUPONES", "INTEGRACION_OBRAS_SOCIALES"]),
    ],
)
def test_with_a_real_module_the_seed_refuses_and_changes_nothing(
    db, monkeypatch, cupones, obras_sociales, nombres
):
    monkeypatch.setattr(
        "scripts.seed.get_settings",
        lambda: SimpleNamespace(
            integracion_cupones=cupones, integracion_obras_sociales=obras_sociales
        ),
    )
    antes = {name: list(db.rows(name)) for name in ("studies", "users", "patients", "coupons")}

    for accion in (seed.run, seed.reset):
        with pytest.raises(SystemExit) as stop:
            accion()
        assert all(nombre in str(stop.value) for nombre in nombres)
        assert "one coupon per patient" in str(stop.value)

    assert {name: db.rows(name) for name in antes} == antes
    assert db.auth.admin.created == 0


def test_the_secrets_are_not_in_the_refusal(db, monkeypatch):
    monkeypatch.setattr(
        "scripts.seed.get_settings",
        lambda: SimpleNamespace(
            integracion_cupones="real",
            integracion_obras_sociales="real",
            cupones_apikey="clave-del-modulo-de-cupones",
            obras_sociales_apikey="clave-del-modulo-de-obras-sociales",
        ),
    )

    with pytest.raises(SystemExit) as stop:
        seed.run()

    assert "clave-del-modulo" not in str(stop.value)
