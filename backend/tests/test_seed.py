"""The demo seed (`make seed`) against the fake Supabase client: no real database is touched."""

import copy
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from app.core.config import get_settings
from app.core.enums import EstadoEstudio
from app.core.errors import BusinessRuleError
from app.integrations import obras_sociales as modulo_obras_sociales
from app.integrations.apigen import ApigenSimulador
from app.integrations.avisos import AvisosSimulador
from app.integrations.cupones import CuponesSimulador
from app.integrations.obras_sociales import ObrasSocialesReal
from app.modules.bioinformatica import notifications
from app.modules.bioinformatica import service as bioinformatics_service
from app.modules.bioinformatica.repository import BioinformaticsRepository
from app.modules.bioinformatica.service import BioinformaticsService
from app.modules.cupones.repositorio_supabase import RepositorioCuponesSupabase
from app.modules.presupuesto_pago.autorizacion import AutorizacionServicio
from app.modules.presupuesto_pago.estado import can_transition
from app.modules.presupuesto_pago.paciente import PacienteServicio
from app.modules.presupuesto_pago.repositorio_supabase import RepositorioEstudiosSupabase
from app.modules.tablero import service as dashboard
from app.modules.tablero.service import DateRange
from app.modules.tablero.source_supabase import SupabaseSource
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
        return SimpleNamespace(user=SimpleNamespace(id=str(uuid.UUID(int=self.created))))

    def delete_user(self, user_id: str) -> None:
        self.db.tables["users"] = [u for u in self.db.rows("users") if u["id"] != user_id]


class FakeStorage:
    """El storage de Supabase en memoria: los buckets con sus archivos."""

    def __init__(self):
        self.files: dict[str, dict[str, bytes]] = {}

    def from_(self, bucket: str):
        files = self.files.setdefault(bucket, {})
        return SimpleNamespace(
            upload=lambda path, file, file_options=None: files.__setitem__(path, file),
            remove=lambda paths: [files.pop(path, None) for path in paths],
            download=lambda path: files[path],
        )


class FakeDb(FakeSupabase):
    def __init__(self, **tables):
        super().__init__(**tables)
        self.auth = SimpleNamespace(admin=FakeAuthAdmin(self))
        self.storage = FakeStorage()

    def rpc(self, name: str, params: dict):
        """Las tres funciones de la base del módulo de bioinformática, como en schema.sql; el
        cambio de estado lo hace `change_study_state_atomic` del fake, igual que ellas."""
        handler = getattr(self, f"_rpc_{name}", None)
        if handler is None:
            return super().rpc(name, params)
        return SimpleNamespace(execute=lambda: SimpleNamespace(data=handler(params)))

    def _next_id(self, name: str) -> int:
        return max([row["id"] for row in self.rows(name)], default=0) + 1

    def _change_state(self, study_id: int, source: str, target: str, user: str) -> dict:
        params = {
            "p_study_id": study_id,
            "p_from_state": source,
            "p_to_state": target,
            "p_changed_by": user,
        }
        return super().rpc("change_study_state_atomic", params).execute().data

    def _rpc_attach_study_raw_data(self, params: dict) -> dict:
        study = next(s for s in self.rows("studies") if s["id"] == params["p_study_id"])
        assert study["state"] == "EnViajeACorea"
        row = {
            "id": self._next_id("raw_data"),
            "study_id": study["id"],
            "file_path": params["p_file_path"],
            "attached_by": params["p_attached_by"],
        }
        row = self.table("raw_data").insert(row).execute().data[0]
        changed = self._change_state(
            study["id"], "EnViajeACorea", "EnElAreaDeBioinformatica", params["p_attached_by"]
        )
        return {"raw_data": row, "study": changed}

    def _rpc_assign_study_analysis(self, params: dict) -> dict:
        study_id = params["p_study_id"]
        row = {
            "id": self._next_id("analyses"),
            "study_id": study_id,
            "bioinformatician_id": params["p_bioinformatician_id"],
            "started_at": self.now(),
            "finished_at": None,
            "outcome": None,
            "result_pdf_path": None,
        }
        row = self.table("analyses").insert(row).execute().data[0]
        changed = self._change_state(
            study_id,
            "EnElAreaDeBioinformatica",
            "EnAnalisisPorUnBioinformatico",
            params["p_bioinformatician_id"],
        )
        return {"analysis": row, "study": changed}

    def _rpc_complete_study_analysis(self, params: dict) -> dict:
        analysis = next(a for a in self.rows("analyses") if a["id"] == params["p_analysis_id"])
        # El PDF tiene que estar en el storage, como lo exige la función
        assert params["p_result_pdf_path"] in self.storage.files["study-results"]
        changed = self._change_state(
            analysis["study_id"],
            "EnAnalisisPorUnBioinformatico",
            "ResultadoDisponible",
            params["p_bioinformatician_id"],
        )
        analysis.update(
            outcome="Negativo",
            result_pdf_path=params["p_result_pdf_path"],
            finished_at=changed["state_changed_at"],
        )
        # El trigger `record_completed_analysis_genes`: los genes del estudio quedan analizados
        for gene in self.rows("study_genes"):
            if gene["study_id"] == analysis["study_id"]:
                self.table("analysis_genes").insert(
                    {"analysis_id": analysis["id"], "gene": gene["gene"]}
                ).execute()
        return {"analysis": dict(analysis), "study": changed}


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
    monkeypatch.delenv("SEED_JOEL_EMAIL", raising=False)
    monkeypatch.delenv("SEED_DOCTOR_EMAIL", raising=False)

    def pathologies_of(self, study_id):
        """El `select` con la relación anidada que el fake no resuelve."""
        links = [r for r in fake.rows("study_pathologies") if r["study_id"] == study_id]
        return [
            {
                "pathologies": next(
                    p for p in fake.rows("pathologies") if p["id"] == link["pathology_id"]
                )
            }
            for link in links
        ]

    def latest_result(self, study_id):
        """El `not_.is_` que el fake no tiene: el último análisis terminado y con PDF."""
        done = [
            a
            for a in fake.rows("analyses")
            if a["study_id"] == study_id and a["finished_at"] and a["result_pdf_path"]
        ]
        return max(done, key=lambda a: a["id"], default=None)

    monkeypatch.setattr(BioinformaticsRepository, "get_study_pathologies", pathologies_of)
    monkeypatch.setattr(BioinformaticsRepository, "get_latest_result", latest_result)
    return fake


@pytest.fixture(autouse=True)
def simulador_de_obras_sociales():
    modulo_obras_sociales.reiniciar_simulador()
    yield
    modulo_obras_sociales.reiniciar_simulador()


@pytest.fixture(autouse=True)
def simulated_modules_by_default(monkeypatch):
    """The tests do not depend on the modes of the developer's `.env`: simulators unless a test
    says otherwise."""
    simulated = get_settings().model_copy(
        update={"integracion_cupones": "simulador", "integracion_obras_sociales": "simulador"}
    )
    monkeypatch.setattr("scripts.seed.get_settings", lambda: simulated)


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
    seed.run(with_filler=False)

    assert len(db.rows("patients")) == 1 + 7
    joel = [s for s in seed_studies(db) if s["patient_id"] == "p-joel"]
    assert [s["state"] for s in joel] == [
        "Creado",
        "Creado",
        "EnViajeACorea",
        "ResultadoDisponible",
    ]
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


def test_reset_keeps_a_payment_outside_the_seed_that_references_a_seed_coupon(db, monkeypatch):
    seed.run()
    coupon = next(c for c in db.rows("coupons") if c["code"] == "CUP-0901")
    # a manual test payment on the study of another doctor, paid with a seed coupon
    db.table("payments").insert(
        {"study_id": 1, "amount_usd": 472, "coupon_id": coupon["id"], "coupon_code": "CUP-0901"}
    ).execute()
    other = next(p for p in db.rows("payments") if p["study_id"] == 1)
    real_table = db.table

    def with_foreign_keys(name):
        query = real_table(name)
        if name == "coupons":
            delete = query.delete

            def checked_delete():
                query.execute = _refuse_if_referenced(db, query.execute)
                return delete()

            query.delete = checked_delete
        return query

    monkeypatch.setattr(db, "table", with_foreign_keys)

    seed.reset()  # payments_coupon_id_fkey would fail here without the fix

    kept = [p for p in db.rows("payments") if p["study_id"] == 1]
    assert [p["id"] for p in kept] == [other["id"]]
    assert kept[0]["coupon_id"] is None
    assert kept[0]["coupon_code"] == "CUP-0901"
    assert db.rows("coupons") == []


def _refuse_if_referenced(db, execute):
    """Emulates the foreign key `payments.coupon_id`: deleting a coupon that a payment still
    references fails, like in the database."""

    def checked():
        referenced = {p["coupon_id"] for p in db.rows("payments") if p.get("coupon_id")}
        doomed = {c["id"] for c in db.rows("coupons") if c["code"] in seed.SEED_COUPONS}
        if referenced & doomed:
            raise RuntimeError('violates foreign key constraint "payments_coupon_id_fkey"')
        return execute()

    return checked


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
    seed.run(with_filler=False)

    filas = coberturas(db)
    assert len(filas) == 3  # Lucia twice and Sofia once
    for fila in filas:
        # the obra social is kept by the id of the module, with the request and its two URLs
        assert fila["insurance_id"] == "sim-osde"
        assert fila["external_id"].startswith("OS-")
        assert "/simulacion/" in fila["authorize_url"] and "/simulacion/" in fila["reject_url"]
        assert fila.get("registered_by") is not None or fila["status"] == "Pendiente"


def test_the_answers_of_the_obra_social_are_the_ones_of_its_module(db):
    seed.run(with_filler=False)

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
        ("real", "real", ["INTEGRACION_CUPONES"]),
    ],
)
def test_with_real_coupons_the_seed_refuses_and_changes_nothing(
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


# --- obras sociales in real mode: one read-only GET, nothing written in the real module --------

OSDE_REAL_ID = "e49f6b78-0000-4000-8000-000000000001"
SWISS_REAL_ID = "b2b8542c-0000-4000-8000-000000000002"
PDF = b"%PDF-1.4 demanda de prueba"
LISTING_PATH = "/functions/v1/api/obras-sociales"


def _listing(*items) -> httpx.Response:
    return httpx.Response(200, json={"datos": list(items), "total_paginas": 1})


OSDE_ITEM = {
    "id": OSDE_REAL_ID,
    "nombre": "OSDE",
    "sigla": "OSDE",
    "rnos_codigo": "4-0080-0",
    "porcentaje_cobertura": 85,
}
SWISS_ITEM = {
    "id": SWISS_REAL_ID,
    "nombre": "Swiss Medical",
    "sigla": "SMG",
    "rnos_codigo": "9-0080-5",
    "porcentaje_cobertura": 80,
}


class ModuloReal:
    """The real module, simulated: it answers the listing and records every request. Any other
    request is answered with a 500 and shows up in `peticiones`."""

    def __init__(self):
        self.peticiones: list[tuple[str, str]] = []
        self.listing = _listing(SWISS_ITEM, OSDE_ITEM)

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.peticiones.append((request.method, request.url.path))
        if request.method == "GET" and request.url.path.endswith("/obras-sociales"):
            return self.listing
        return httpx.Response(500, json={"error": {"mensaje": "unexpected request"}})

    def client(self) -> ObrasSocialesReal:
        return ObrasSocialesReal(transport=httpx.MockTransport(self.handler))


@pytest.fixture
def modulo_real(db, monkeypatch) -> ModuloReal:
    """INTEGRACION_OBRAS_SOCIALES=real with a simulated module behind. Coupons stay simulated."""
    modulo = ModuloReal()
    reales = get_settings().model_copy(
        update={
            "integracion_cupones": "simulador",
            "integracion_obras_sociales": "real",
            "obras_sociales_url": "https://modulo.test/functions/v1/api",
            "obras_sociales_apikey": "clave-de-prueba",
        }
    )
    monkeypatch.setattr("scripts.seed.get_settings", lambda: reales)
    monkeypatch.setattr("app.integrations.obras_sociales.get_settings", lambda: reales)
    monkeypatch.setattr("scripts.seed.ObrasSocialesReal", modulo.client)
    return modulo


def servicios_de_la_demo(modulo: ModuloReal):
    """The services the screens use, with the same read-only adapter and the same database."""
    adaptador = seed.ObrasSocialesSoloLectura(modulo.client())
    estudios = RepositorioEstudiosSupabase()
    return (
        AutorizacionServicio(estudios, AvisosSimulador(), adaptador),
        PacienteServicio(
            estudios, adaptador, AvisosSimulador(), CuponesSimulador(), RepositorioCuponesSupabase()
        ),
    )


def test_real_obras_sociales_resolve_osde_by_rnos_with_a_single_read(db, modulo_real):
    seed.run(with_filler=False)

    assert modulo_real.peticiones == [("GET", LISTING_PATH)]
    filas = coberturas(db)
    assert len(filas) == 3
    for fila in filas:
        assert fila["insurance_name"] == "OSDE"
        assert fila["insurance_id"] == OSDE_REAL_ID
        # stored directly: no request in the real module, so no external id and no URLs
        assert not fila.get("external_id")
        assert not fila.get("authorize_url") and not fila.get("reject_url")
    por_estado = {f["status"]: f for f in filas}
    assert set(por_estado) == {"Pendiente", "Autorizado", "Rechazado"}
    assert por_estado["Autorizado"]["coverage_pct"] == 85
    assert por_estado["Rechazado"]["rejection_reason"] == "La obra social no cubre el estudio."
    assert {s["state"] for s in seed_studies(db)} == {e.value for e in EstadoEstudio}


def test_real_mode_registering_the_answer_updating_and_the_demand_never_write(db, modulo_real):
    seed.run(with_filler=False)
    autorizaciones, pacientes = servicios_de_la_demo(modulo_real)
    por_estado = {f["status"]: f for f in coberturas(db)}
    pendiente, rechazada = por_estado["Pendiente"]["study_id"], por_estado["Rechazado"]["study_id"]
    lucia = "seed.lucia.fernandez@example.com"
    antes = len(modulo_real.peticiones)

    # "registrar autorización" on the pending coverage: answered here only
    registrada = autorizaciones.registrar_respuesta(pendiente, "Autorizado", None, "u-admin")
    assert registrada.estado == "Autorizado"
    assert registrada.porcentaje == 85

    # "actualizar estado": there is no request in the module, so it says so without calling it
    with pytest.raises(BusinessRuleError) as sin_solicitud:
        autorizaciones.actualizar_estado(rechazada)
    assert sin_solicitud.value.code == "sin_solicitud"

    # the demand flow on the rejected coverage: the patient sends it, the administrative user
    # answers it, and the module is never asked
    pacientes.enviar_demanda(lucia, rechazada, PDF, "demanda.pdf")
    resuelta = autorizaciones.registrar_respuesta(
        rechazada, "Autorizado", None, "u-admin", porcentaje=100
    )
    assert resuelta.estado == "Autorizado"

    assert modulo_real.peticiones[antes:] == []
    assert {metodo for metodo, _ in modulo_real.peticiones} == {"GET"}


def test_real_mode_stops_with_a_clear_message_if_osde_is_not_listed(db, modulo_real):
    modulo_real.listing = _listing(SWISS_ITEM)
    antes = {name: list(db.rows(name)) for name in ("studies", "users", "patients", "coupons")}

    with pytest.raises(SystemExit) as stop:
        seed.run()

    assert "4-0080-0" in str(stop.value) and "Nothing was changed" in str(stop.value)
    assert {name: db.rows(name) for name in antes} == antes
    assert db.auth.admin.created == 0
    assert modulo_real.peticiones == [("GET", LISTING_PATH)]


def test_real_mode_stops_with_a_clear_message_if_the_listing_is_unavailable(db, modulo_real):
    modulo_real.listing = httpx.Response(503, json={})

    with pytest.raises(SystemExit) as stop:
        seed.run()

    assert "could not be read" in str(stop.value)
    assert "clave-de-prueba" not in str(stop.value)
    assert db.auth.admin.created == 0


def test_real_mode_still_refuses_with_real_coupons(db, modulo_real, monkeypatch):
    reales = get_settings().model_copy(
        update={"integracion_cupones": "real", "integracion_obras_sociales": "real"}
    )
    monkeypatch.setattr("scripts.seed.get_settings", lambda: reales)

    for accion in (seed.run, seed.reset):
        with pytest.raises(SystemExit) as stop:
            accion()
        assert "INTEGRACION_CUPONES" in str(stop.value)

    assert modulo_real.peticiones == []
    assert db.auth.admin.created == 0


def test_the_read_only_adapter_raises_on_every_write_and_reads_the_listing(modulo_real):
    adaptador = seed.ObrasSocialesSoloLectura(modulo_real.client())

    assert [o.rnos for o in adaptador.listar_obras_sociales()] == ["9-0080-5", "4-0080-0"]
    escrituras = [
        lambda: adaptador.crear_solicitud(OSDE_REAL_ID, "Paciente", "2026-12-01", 1),
        lambda: adaptador.autorizar("https://x/simulacion/t/autorizar", 85, "s"),
        lambda: adaptador.rechazar("https://x/simulacion/t/rechazar", "motivo", "s"),
        lambda: adaptador.cargar_demanda("s", PDF),
        lambda: adaptador.autorizar_demanda("https://x/simulacion/t/autorizar", 85, "s"),
        lambda: adaptador.rechazar_demanda("https://x/simulacion/t/rechazar", "motivo", "s"),
    ]
    for escritura in escrituras:
        with pytest.raises(RuntimeError):
            escritura()

    assert modulo_real.peticiones == [("GET", LISTING_PATH)]


# --- filler studies and retime (management dashboard) -----------------------------------------

FILLER_DOCTOR = "seed.relleno.medico@example.com"
WALKTHROUGH = ("p-joel", "Lucía", "Sofía", "Martín")


def filler_studies(db) -> list[dict]:
    doctor = user_id(db, FILLER_DOCTOR)
    return [s for s in db.rows("studies") if s["requested_by"] == doctor]


def walkthrough_study_ids(db) -> list[int]:
    """The studies of Joel, Lucía, Sofía and Martín: the ones the live demo consumes."""
    patients = {
        p["id"]
        for p in db.rows("patients")
        if p["id"] == "p-joel" or p["first_name"] in WALKTHROUGH
    }
    return [s["id"] for s in db.rows("studies") if s["patient_id"] in patients and s["id"] != 1]


def rows_of(db, names, study_ids) -> dict:
    return {
        name: sorted(
            (dict(r) for r in db.rows(name) if r.get("study_id", r.get("id")) in study_ids),
            key=lambda r: r["id"],
        )
        for name in names
    }


def test_the_filler_studies_are_thirty_and_belong_to_their_own_doctor(db):
    seed.run()

    studies = filler_studies(db)
    assert len(studies) == 30
    # the demo doctor still owns exactly the studies of the walkthrough
    assert len(seed_studies(db)) == 18
    assert {s["patient_id"] for s in studies}.isdisjoint(
        {s["patient_id"] for s in seed_studies(db)}
    )


def test_the_filler_studies_cover_the_flow_with_every_kind_of_payment(db):
    seed.run()

    ids = {s["id"] for s in filler_studies(db)}
    states = {s["state"] for s in filler_studies(db)}
    assert {"Creado", "Pagado", "Autorizado", "Rechazado", "ResultadoDisponible"} <= states
    methods = {p["method"].split(" (")[0] for p in db.rows("payments") if p["study_id"] in ids}
    assert methods == {"simulado", "mercadopago_credit_card", "obra_social"}
    # every filler study has its budget, and the amounts are not all the same
    budgets = {b["study_id"]: b["amount_usd"] for b in db.rows("budgets") if b["study_id"] in ids}
    assert set(budgets) == ids and len(set(budgets.values())) > 1


def test_the_filler_studies_never_show_up_in_the_trays_of_the_demo_users(db):
    ctx, _placed = seed.run()

    ids = {s["id"] for s in filler_studies(db)}
    estudios = RepositorioEstudiosSupabase()
    # the administrative user: budgets to issue, answers of the obra social, resamplings
    assert not ids & {e.id for e in estudios.listar_creados_sin_presupuesto()}
    assert not ids & {p.estudio_id for p in ctx.authorizations.listar_pendientes()}
    assert not ids & {e.estudio_id for e in ctx.service.estudios_remuestreables()}
    # no appointment, no sample and no resampling: no slot of the walkthrough is taken
    for name in ("appointments", "samples", "resamplings"):
        assert not ids & {r["study_id"] for r in db.rows(name)}
    # the demo doctor and the walkthrough patients own none of them
    assert not ids & {s["id"] for s in seed_studies(db)}


def test_the_filler_does_not_change_the_walkthrough_studies(db):
    seed.run(with_filler=False)
    before = {(s["id"], s["patient_id"], s["state"]) for s in seed_studies(db)}

    seed.run()

    assert {(s["id"], s["patient_id"], s["state"]) for s in seed_studies(db)} == before


def test_without_filler_nothing_of_it_is_loaded(db):
    seed.run(with_filler=False)

    assert filler_studies_exist(db) is False


def filler_studies_exist(db) -> bool:
    return any(u["email"] == FILLER_DOCTOR for u in db.rows("users"))


def test_changing_the_state_stamps_state_changed_at(db):
    seed.run()

    for study in db.rows("studies"):
        changes = [h for h in db.rows("study_state_history") if h["study_id"] == study["id"]]
        if len(changes) > 1:
            assert study.get("state_changed_at") is not None


def test_reset_removes_the_filler_too_and_it_loads_again(db):
    seed.run()

    seed.reset()

    assert [s["id"] for s in db.rows("studies")] == [1]
    assert [p["id"] for p in db.rows("patients")] == ["p-joel"]
    assert {u["email"] for u in db.rows("users")} == {JOEL_EMAIL, "otro.medico@example.com"}
    seed.run()
    assert len(filler_studies(db)) == 30


def test_retime_gives_the_filler_studies_ordered_dates_spread_over_months(db):
    ctx, _ = seed.run(with_retime=True)

    now = ctx.now
    months = set()
    for study in filler_studies(db):
        history = sorted(
            (h for h in db.rows("study_state_history") if h["study_id"] == study["id"]),
            key=lambda h: h["id"],
        )
        moments = [datetime.fromisoformat(h["changed_at"]) for h in history]
        assert moments == sorted(moments) and len(set(moments)) == len(moments)
        assert moments[-1] < now
        assert study["created_at"] == history[0]["changed_at"]
        assert study["state_changed_at"] == history[-1]["changed_at"]
        months.add(moments[0].strftime("%Y-%m"))
        budget = next(b for b in db.rows("budgets") if b["study_id"] == study["id"])
        assert (
            history[0]["changed_at"]
            < budget["issued_at"]
            < (history[1]["changed_at"] if len(history) > 1 else now.isoformat())
        )
    assert len(months) >= 4


def test_the_payment_is_dated_when_the_study_was_paid_or_authorized(db):
    seed.run(with_retime=True)

    for study in filler_studies(db):
        change = next(
            (
                h
                for h in sorted(db.rows("study_state_history"), key=lambda h: h["id"])
                if h["study_id"] == study["id"] and h["to_state"] in ("Pagado", "Autorizado")
            ),
            None,
        )
        for payment in (p for p in db.rows("payments") if p["study_id"] == study["id"]):
            assert payment["paid_at"] == change["changed_at"]


def test_retime_leaves_the_walkthrough_studies_and_every_appointment_as_they_were(db):
    seed.run()
    ids = walkthrough_study_ids(db)
    tables = ("studies", "study_state_history", "budgets", "payments", "authorizations")
    before = rows_of(db, tables, set(ids))
    appointments = [dict(a) for a in db.rows("appointments")]
    states = {s["id"]: s["state"] for s in db.rows("studies")}

    seed.run(with_retime=True)

    assert rows_of(db, tables, set(ids)) == before
    assert [dict(a) for a in db.rows("appointments")] == appointments
    # nobody changed state or id
    assert {s["id"]: s["state"] for s in db.rows("studies")} == states


def test_retime_is_idempotent(db):
    seed.run(with_retime=True)
    tables = ("studies", "study_state_history", "budgets", "payments", "authorizations")
    every = {s["id"] for s in db.rows("studies")}
    first = rows_of(db, tables, every)

    seed.run(with_retime=True)

    assert rows_of(db, tables, every) == first


def test_retime_also_dates_the_studies_of_the_walkthrough_that_are_not_live(db):
    seed.run()
    ids = {s["id"] for s in seed_studies(db)} - set(walkthrough_study_ids(db))
    before = {s["id"]: s["created_at"] for s in db.rows("studies") if s["id"] in ids}

    seed.run(with_retime=True)

    after = {s["id"]: s["created_at"] for s in db.rows("studies") if s["id"] in ids}
    assert after != before and all(a < before[i] for i, a in after.items())


def test_the_dashboard_shows_spread_with_the_retimed_seed(db):
    seed.run(with_retime=True)

    snapshot = SupabaseSource().load()
    period = DateRange()
    times = dashboard.times(snapshot, period)
    cash = dashboard.cash(snapshot, period)

    assert len(times.monthly_by_state) >= 4
    assert len({t.mean_seconds for t in times.by_state}) > 3
    assert times.request_to_result.studies >= 15
    assert len(cash.monthly) >= 4 and cash.discount_usd > 0
    assert cash.invoiced_to_insurers
    stuck = dashboard.bottlenecks(snapshot, period, datetime.now(UTC))
    assert {s.state for s in stuck.stuck_now} >= {"Creado", "Pagado", "Autorizado"}
    delays = dashboard.payment_delays(snapshot, datetime.now(UTC), 7)
    assert delays.overdue and dashboard.debts(snapshot, period, datetime.now(UTC)).by_patient


# --- the reset knows every table that points to studies -----------------------------------------

SCHEMA = Path(__file__).resolve().parents[2] / "supabase" / "schema.sql"
STUDY_REFERENCE = re.compile(
    r"references\s+(?:public\.)?studies\b\s*(?:\(\s*\w+\s*\))?(\s+on\s+delete\s+(cascade|set\s+null))?",
    re.IGNORECASE,
)
STATEMENT_TABLE = re.compile(
    r"(?:create\s+table(?:\s+if\s+not\s+exists)?|alter\s+table(?:\s+only)?)\s+(?:public\.)?(\w+)",
    re.IGNORECASE,
)


def tables_pointing_to_studies() -> dict[str, bool]:
    """Every table of `schema.sql` with a foreign key to `studies`, and whether it blocks the
    delete of a study (no `on delete cascade` or `set null`)."""
    text = re.sub(r"--[^\n]*", "", SCHEMA.read_text(encoding="utf-8"))
    found: dict[str, bool] = {}
    for statement in text.split(";"):
        references = list(STUDY_REFERENCE.finditer(statement))
        table_name = STATEMENT_TABLE.search(statement)
        if references and table_name:
            blocks = any(r.group(1) is None for r in references)
            found[table_name.group(1)] = found.get(table_name.group(1), False) or blocks
    return found


def test_the_parser_of_the_schema_finds_the_tables_that_point_to_studies():
    found = tables_pointing_to_studies()

    assert {"payments", "appointments", "samples", "resamplings", "raw_data", "analyses"} <= {
        name for name, blocks in found.items() if blocks
    }
    assert found["budgets"] is False and found["study_genes"] is False


def test_the_reset_knows_every_table_with_a_foreign_key_to_studies():
    unknown = set(tables_pointing_to_studies()) - set(seed.STUDY_DEPENDENTS)

    assert not unknown, (
        f"supabase/schema.sql has tables that reference studies and the reset of the seed does "
        f"not delete: {sorted(unknown)}. Add them to STUDY_DEPENDENTS in scripts/seed.py."
    )


def test_the_reset_deletes_study_genes_before_the_analyses_they_point_to():
    order = seed.STUDY_DEPENDENTS

    assert order.index("study_genes") < order.index("analyses")
    assert len(order) == len(set(order))


def test_reset_deletes_the_dependents_that_block_the_delete_of_the_studies(db, monkeypatch):
    """With the foreign keys of schema.sql emulated: raw_data, analyses (and the variants and the
    genes that point to them) and a notification hang from a seed study."""
    seed.run(with_filler=False)
    seed_ids = [s["id"] for s in seed_studies(db)]
    mine, kept = seed_ids[0], 1  # study 1 belongs to another doctor and stays
    for study in (mine, kept):
        db.table("raw_data").insert({"id": study, "study_id": study, "file_path": "x"}).execute()
        db.table("analyses").insert({"id": study, "study_id": study}).execute()
        db.table("variants").insert({"analysis_id": study, "gene": "GLA"}).execute()
        db.table("notifications").insert({"study_id": study, "message": "m"}).execute()
    db.table("study_genes").insert({"study_id": mine, "gene": "ZZZ", "analysis_id": mine}).execute()
    blocking = {name for name, blocks in tables_pointing_to_studies().items() if blocks}
    real_table = db.table

    def with_foreign_keys(name):
        query = real_table(name)
        if name in ("studies", "analyses"):
            execute = query.execute

            def checked():
                if query.mode == "delete":
                    _refuse_if_pointed_to(db, name, query, blocking)
                result = execute()
                if query.mode == "delete" and name == "analyses":  # variants: on delete cascade
                    alive = {a["id"] for a in db.rows("analyses")}
                    db.tables["variants"] = [
                        v for v in db.rows("variants") if v["analysis_id"] in alive
                    ]
                return result

            query.execute = checked
        return query

    monkeypatch.setattr(db, "table", with_foreign_keys)

    seed.reset()  # raw_data_study_id_fkey would fail here without the fix

    for name in ("raw_data", "analyses", "notifications"):
        assert [r["study_id"] for r in db.rows(name)] == [kept]
    assert [v["analysis_id"] for v in db.rows("variants")] == [kept]
    assert [s["id"] for s in db.rows("studies")] == [kept]


def _refuse_if_pointed_to(db, name, query, blocking) -> None:
    """The foreign keys: a study with rows in a blocking table, or an analysis a gene points to,
    cannot be deleted."""
    doomed = [r for r in db.rows(name) if all(f(r) for f in query.filters)]
    if name == "studies":
        for table_name in blocking:
            pointed = {r["study_id"] for r in db.rows(table_name)}
            if pointed & {r["id"] for r in doomed}:
                raise RuntimeError(f'violates foreign key constraint "{table_name}_study_id_fkey"')
    else:
        pointed = {g["analysis_id"] for g in db.rows("study_genes") if g.get("analysis_id")}
        if pointed & {r["id"] for r in doomed}:
            raise RuntimeError('violates foreign key constraint "study_genes_analysis_id_fkey"')


# --- owners (`--owner`): a copy of the demo data per team member ---------------------------------

SANTI_DOCTOR = "seed.santi.medico@example.com"


def doctor_rows(db, email: str, name: str, column: str) -> list[dict]:
    doctor = user_id(db, email)
    return [r for r in db.rows(name) if r[column] == doctor]


def snapshot_of_owner(db, email: str) -> dict:
    """Everything that hangs from one doctor: studies, patients, their state history, accounts."""
    prefix = "seed.santi." if email == SANTI_DOCTOR else "seed."
    studies = doctor_rows(db, email, "studies", "requested_by")
    ids = {s["id"] for s in studies}
    return {
        "studies": sorted((s["id"], s["state"]) for s in studies),
        "patients": sorted(p["id"] for p in doctor_rows(db, email, "patients", "registered_by")),
        "history": sorted(h["id"] for h in db.rows("study_state_history") if h["study_id"] in ids),
        "budgets": sorted(b["study_id"] for b in db.rows("budgets") if b["study_id"] in ids),
        "accounts": sorted(
            u["email"]
            for u in db.rows("users")
            if u["email"].startswith(prefix)
            and (prefix != "seed." or not u["email"].startswith("seed.santi."))
        ),
    }


def test_an_owner_has_its_own_accounts_studies_patients_dnis_and_coupons(db):
    seed.run()
    seed.run(owner="santi")

    mine = doctor_rows(db, SANTI_DOCTOR, "studies", "requested_by")
    assert len(mine) == len(doctor_rows(db, SEED_DOCTOR, "studies", "requested_by")) + 30
    assert {p["registered_by"] for p in db.rows("patients") if p["dni"].startswith("1")} == {
        user_id(db, SANTI_DOCTOR)
    }
    santi_patients = doctor_rows(db, SANTI_DOCTOR, "patients", "registered_by")
    shared_patients = doctor_rows(db, SEED_DOCTOR, "patients", "registered_by")
    assert not {p["dni"] for p in santi_patients} & {p["dni"] for p in shared_patients}
    emails = {u["email"] for u in db.rows("users")}
    assert "seed.santi.administrativo@example.com" in emails
    assert "seed.santi.lucia.fernandez@example.com" in emails
    codes = {c["code"] for c in db.rows("coupons")}
    assert {"CUP-0901", "CUP-0902"} <= codes
    santi_codes = codes - {"CUP-0901", "CUP-0902"}
    assert len(santi_codes) == 2 and all(c.startswith("CUP-S") for c in santi_codes)
    # Joel's patient is the real one both owners reuse: nobody registers a second one
    assert [p["dni"] for p in db.rows("patients") if p["account_user_id"] == JOEL_ID] == [
        "30555666"
    ]


def test_reset_of_one_owner_leaves_the_shared_rows_as_they_were(db):
    seed.run()
    seed.run(owner="santi")
    shared_before = snapshot_of_owner(db, SEED_DOCTOR)
    shared_coupons = [dict(c) for c in db.rows("coupons") if c["code"] in seed.SEED_COUPONS]
    other = [dict(s) for s in db.rows("studies") if s["requested_by"] == OTHER_DOCTOR]

    seed.reset(owner="santi")

    assert snapshot_of_owner(db, SEED_DOCTOR) == shared_before
    assert [dict(c) for c in db.rows("coupons")] == shared_coupons
    assert [dict(s) for s in db.rows("studies") if s["requested_by"] == OTHER_DOCTOR] == other
    assert not [u for u in db.rows("users") if u["email"].startswith("seed.santi.")]
    assert not [
        p
        for p in db.rows("patients")
        if p["registered_by"]
        not in {
            OTHER_DOCTOR,
            user_id(db, SEED_DOCTOR),
            user_id(db, "seed.relleno.medico@example.com"),
        }
    ]
    # and it loads again, next to the shared one
    seed.run(owner="santi")
    assert {s["state"] for s in doctor_rows(db, SANTI_DOCTOR, "studies", "requested_by")} >= {
        e.value for e in EstadoEstudio
    }


def test_reset_of_shared_leaves_the_rows_of_an_owner_as_they_were(db):
    seed.run()
    seed.run(owner="santi")
    santi_before = snapshot_of_owner(db, SANTI_DOCTOR)

    seed.reset()

    assert snapshot_of_owner(db, SANTI_DOCTOR) == santi_before
    assert not [
        u for u in db.rows("users") if re.fullmatch(r"seed\.[a-z]+@example\.com", u["email"])
    ]


def test_the_reset_of_an_owner_removes_its_invoices_audit_entries_and_notifications(db):
    seed.run(with_filler=False)
    seed.run(with_filler=False, owner="santi")
    mine = [s["id"] for s in doctor_rows(db, SANTI_DOCTOR, "studies", "requested_by")]
    theirs = [s["id"] for s in doctor_rows(db, SEED_DOCTOR, "studies", "requested_by")]
    santi_patient = doctor_rows(db, SANTI_DOCTOR, "patients", "registered_by")[0]["id"]
    santi_admin = user_id(db, "seed.santi.administrativo@example.com")
    for ids, owner_user in ((mine, santi_admin), (theirs, user_id(db, SEED_ADMIN))):
        payment = next(p for p in db.rows("payments") if p["study_id"] in ids)
        db.table("invoices").insert(
            {"study_id": payment["study_id"], "payment_id": payment["id"], "amount": 1}
        ).execute()
        db.table("notifications").insert({"study_id": ids[0], "message": "m"}).execute()
        db.table("audit_log").insert(
            {"entity": "estudio", "entity_id": str(ids[0]), "action": "pago"}
        ).execute()
        db.table("audit_log").insert(
            {"entity": "paciente", "entity_id": "x", "action": "a", "changed_by": owner_user}
        ).execute()
    db.table("audit_log").insert(
        {"entity": "historia_clinica", "entity_id": santi_patient, "action": "a"}
    ).execute()
    db.table("audit_log").insert({"entity": "lote", "entity_id": "7", "action": "a"}).execute()
    shared_audit = [dict(r) for r in db.rows("audit_log") if r["entity_id"] == str(theirs[0])]

    seed.reset(owner="santi")

    assert {r["study_id"] for r in db.rows("invoices")} <= set(theirs) and db.rows("invoices")
    assert {r["study_id"] for r in db.rows("notifications")} == {theirs[0]}
    audit = db.rows("audit_log")
    assert not [r for r in audit if r["entity_id"] in (str(mine[0]), santi_patient)]
    assert not [r for r in audit if r.get("changed_by") == santi_admin]
    assert {r["entity_id"] for r in audit if r["entity"] == "lote"} == {"7"}
    assert shared_audit and all(row in audit for row in shared_audit)
    assert len([r for r in audit if r.get("changed_by") == user_id(db, SEED_ADMIN)]) >= 1


def filled(db) -> dict:
    """The tables with rows (a read creates an empty entry in the fake)."""
    return copy.deepcopy({name: rows for name, rows in db.tables.items() if rows})


def test_dry_run_writes_nothing_and_says_what_it_would_do(db, monkeypatch, capsys):
    seed.run(with_filler=False)
    seed.run(with_filler=False, owner="santi")
    before = filled(db)
    created = db.auth.admin.created
    writes = []
    real_table = db.table

    def spy(name):
        query = real_table(name)
        execute = query.execute

        def checked():
            if query.mode != "select":
                writes.append((name, query.mode))
            return execute()

        query.execute = checked
        return query

    monkeypatch.setattr(db, "table", spy)
    monkeypatch.setattr(
        db, "rpc", lambda *a, **k: pytest.fail("a dry-run must not call any function")
    )
    monkeypatch.setattr(
        db.auth.admin, "delete_user", lambda *a: pytest.fail("a dry-run deletes no account")
    )
    capsys.readouterr()

    seed.dry_run(owner="santi", with_reset=True, with_retime=True)
    reset_output = capsys.readouterr().out
    seed.reset(owner="santi", dry_run=True)
    seed.dry_run(owner="maria")
    new_owner_output = capsys.readouterr().out

    assert writes == []
    assert filled(db) == before and db.auth.admin.created == created
    assert "seed.santi.medico@example.com" in reset_output and "would create" in reset_output
    assert "nothing was written" in reset_output
    assert "seed.maria.medico@example.com" in new_owner_output
    assert "seed.medico@example.com" not in reset_output


def test_seed_studies_never_join_or_close_a_batch(db):
    """The batches are shared: the seed moves the studies with `change_study_state`, which does
    not read or write `batch_id`, so a seed study is never added to the open batch of another."""
    db.table("batches").insert({"id": 5, "state": "Abierto"}).execute()
    db.table("studies").update({"batch_id": 5}).eq("id", 1).execute()
    batches = [dict(b) for b in db.rows("batches")]

    seed.run()
    seed.run(owner="santi")
    seed.reset(owner="santi")
    seed.reset()

    assert [dict(b) for b in db.rows("batches")] == batches
    assert [s["batch_id"] for s in db.rows("studies")] == [5]
    seed.run(owner="santi")
    assert {
        s.get("batch_id") for s in doctor_rows(db, SANTI_DOCTOR, "studies", "requested_by")
    } == {None}


def history_dates(db, doctor_email: str) -> list[tuple]:
    ids = {s["id"] for s in doctor_rows(db, doctor_email, "studies", "requested_by")}
    return sorted(
        (h["id"], h["changed_at"]) for h in db.rows("study_state_history") if h["study_id"] in ids
    ) + sorted((s["id"], s["created_at"]) for s in db.rows("studies") if s["id"] in ids)


def test_retime_of_an_owner_only_moves_the_dates_of_its_own_rows(db):
    seed.run(with_retime=True)
    seed.run(owner="santi")
    shared = history_dates(db, SEED_DOCTOR) + history_dates(db, "seed.relleno.medico@example.com")
    other = [dict(s) for s in db.rows("studies") if s["requested_by"] == OTHER_DOCTOR]
    santi_before = history_dates(db, SANTI_DOCTOR)

    _, placed = seed.run(with_retime=True, owner="santi")

    assert (
        history_dates(db, SEED_DOCTOR) + history_dates(db, "seed.relleno.medico@example.com")
        == shared
    )
    assert [dict(s) for s in db.rows("studies") if s["requested_by"] == OTHER_DOCTOR] == other
    assert history_dates(db, SANTI_DOCTOR) != santi_before
    assert len(placed) == 30
    assert {s["requested_by"] for s in db.rows("studies") if s["id"] in {i for i, _ in placed}} == {
        user_id(db, SANTI_DOCTOR)
    }


def test_the_owner_names_are_validated():
    assert seed.parse_owner(" Santi ") == "santi"
    assert seed.parse_owner("shared") == seed.SHARED
    for bad in ("relleno", "medico", "lucia", "a", "con espacio", "x.y", "9abc"):
        with pytest.raises(ValueError):
            seed.parse_owner(bad)


def test_the_dnis_and_the_coupon_codes_of_the_owners_do_not_overlap_the_shared_ones():
    shared = seed.Namespace()
    santi = seed.Namespace("santi")

    assert shared.coupons == ("CUP-0901", "CUP-0902")
    assert santi.coupons != shared.coupons and santi.coupons[0].startswith("CUP-S")
    base = [dni for *_, dni, _ in seed.PLAN] + [str(91000000 + i) for i in range(1, 13)]
    mapped = [santi.dni(d) for d in base if d != seed.JOEL_DNI]
    assert len(set(mapped)) == len(mapped)
    assert not set(mapped) & set(base) and all(len(d) == 8 for d in mapped)
    assert santi.dni(seed.JOEL_DNI) == seed.JOEL_DNI


def test_two_owners_with_the_same_slot_stop_instead_of_mixing_their_patients(db, monkeypatch):
    monkeypatch.setattr(seed.Namespace, "slot", property(lambda self: 7))
    seed.run(with_filler=False, owner="santi")
    before = filled(db)

    with pytest.raises(SystemExit, match="another owner"):
        seed.run(with_filler=False, owner="maria")

    assert filled(db) == before


# --- Joel por su cuenta, su médico y el estudio de reanálisis ---------------------------------

REAL_JOEL = "santic+paciente@gmail.com"
REAL_DOCTOR = "santic+medico@gmail.com"


def real_accounts(db) -> None:
    """Una cuenta de paciente con su paciente y una de médico, que ya existían (con sus estudios)."""
    db.table("users").insert(
        {"id": "u-real-joel", "email": REAL_JOEL, "role": "paciente"}
    ).execute()
    db.table("users").insert(
        {"id": "u-real-doc", "email": REAL_DOCTOR, "role": "medico_tratante"}
    ).execute()
    db.table("patients").insert(
        {
            "id": "p-real",
            "account_user_id": "u-real-joel",
            "dni": "11222333",
            "first_name": "Santi",
            "last_name": "Paciente",
            "registered_by": "u-real-doc",
        }
    ).execute()


def joel_studies(db, patient_id: str) -> list[dict]:
    return sorted(
        (s for s in db.rows("studies") if s["patient_id"] == patient_id), key=lambda s: s["id"]
    )


def test_joel_is_resolved_through_the_account_of_seed_joel_email(db, monkeypatch):
    real_accounts(db)
    monkeypatch.setenv("SEED_JOEL_EMAIL", REAL_JOEL)
    patients = [dict(p) for p in db.rows("patients")]

    ctx, _ = seed.run(with_filler=False)

    # los estudios y el cupón de Joel son los de ESE paciente; el de example.com no se toca
    assert len(joel_studies(db, "p-real")) == 4
    assert joel_studies(db, "p-joel") == [s for s in db.rows("studies") if s["id"] == 1]
    assert ctx.patients["joel"]["id"] == "p-real"
    coupon = next(c for c in db.rows("coupons") if c["code"] == "CUP-0901")
    assert coupon["patient_id"] == "p-real"
    # nunca se modificó ni se creó un paciente para esa cuenta
    for before in patients:
        assert next(p for p in db.rows("patients") if p["id"] == before["id"]) == before
    assert len([p for p in db.rows("patients") if p["account_user_id"] == "u-real-joel"]) == 1


def test_without_seed_joel_email_joel_is_still_the_patient_of_the_dni(db):
    ctx, _ = seed.run(with_filler=False)

    assert ctx.patients["joel"]["id"] == "p-joel"


@pytest.mark.parametrize("what", ["no_account", "no_patient"])
def test_if_the_account_or_its_patient_do_not_exist_it_stops_and_changes_nothing(
    db, monkeypatch, what
):
    if what == "no_patient":
        db.table("users").insert({"id": "u-x", "email": REAL_JOEL, "role": "paciente"}).execute()
    monkeypatch.setenv("SEED_JOEL_EMAIL", REAL_JOEL)
    before = filled(db)

    with pytest.raises(SystemExit, match="SEED_JOEL_EMAIL|has no patient"):
        seed.run(with_filler=False)

    assert filled(db) == before


@pytest.mark.parametrize("email", ["nadie@gmail.com", JOEL_EMAIL])
def test_seed_doctor_email_must_be_an_existing_treating_doctor(db, monkeypatch, email):
    monkeypatch.setenv("SEED_DOCTOR_EMAIL", email)
    before = filled(db)

    with pytest.raises(SystemExit, match="SEED_DOCTOR_EMAIL"):
        seed.run(with_filler=False)

    assert filled(db) == before


def test_seed_doctor_email_requests_only_the_studies_of_joel_and_marks_them(db, monkeypatch):
    real_accounts(db)
    db.table("studies").insert(
        {"patient_id": "p-real", "requested_by": "u-real-doc", "state": "Creado"}
    ).execute()
    manual = [dict(s) for s in db.rows("studies") if s["requested_by"] == "u-real-doc"]
    monkeypatch.setenv("SEED_JOEL_EMAIL", REAL_JOEL)
    monkeypatch.setenv("SEED_DOCTOR_EMAIL", REAL_DOCTOR)

    seed.run(with_filler=False, owner="santi")

    mine = [s for s in db.rows("studies") if s["requested_by"] == "u-real-doc"]
    assert len(mine) == 1 + 4  # el manual y los 4 de Joel: el médico los ve en su lista
    # el resto del recorrido lo pide el médico del owner
    santi = user_id(db, SANTI_DOCTOR)
    assert {s["requested_by"] for s in db.rows("studies") if s["patient_id"] != "p-real"} <= {
        santi,
        OTHER_DOCTOR,
    }
    # un segundo run no repite nada, aunque el médico ya tenga un estudio de ese paciente
    seed.run(with_filler=False, owner="santi")
    assert len([s for s in db.rows("studies") if s["requested_by"] == "u-real-doc"]) == 5
    assert manual[0] in [dict(s) for s in db.rows("studies")]


def test_reset_of_the_owner_removes_the_marked_studies_but_not_the_manual_ones(db, monkeypatch):
    real_accounts(db)
    db.table("studies").insert(
        {"patient_id": "p-real", "requested_by": "u-real-doc", "state": "Creado"}
    ).execute()
    manual = [dict(s) for s in db.rows("studies") if s["requested_by"] == "u-real-doc"]
    monkeypatch.setenv("SEED_JOEL_EMAIL", REAL_JOEL)
    monkeypatch.setenv("SEED_DOCTOR_EMAIL", REAL_DOCTOR)
    seed.run(with_filler=False)  # la copia de shared, con el mismo médico
    seed.run(with_filler=False, owner="santi")
    shared_joel = [s["id"] for s in db.rows("studies") if s["requested_by"] == "u-real-doc"]
    assert len(shared_joel) == 1 + 4 + 4

    seed.reset(owner="santi")

    left = [s for s in db.rows("studies") if s["requested_by"] == "u-real-doc"]
    assert len(left) == 1 + 4  # el manual y los de shared
    assert manual[0] in left
    assert [u["id"] for u in db.rows("users") if u["email"] == REAL_DOCTOR] == ["u-real-doc"]
    assert [u["id"] for u in db.rows("users") if u["email"] == REAL_JOEL] == ["u-real-joel"]
    assert [p["id"] for p in db.rows("patients") if p["id"] == "p-real"] == ["p-real"]


def reanalysis_study(db, doctor_email: str) -> dict:
    return next(
        s
        for s in doctor_rows(db, doctor_email, "studies", "requested_by")
        if s["state"] == "ResultadoDisponible" and s["patient_id"] == "p-joel"
    )


def test_the_fourth_study_of_joel_reaches_the_result_through_the_real_services(db):
    seed.run(with_filler=False)
    study = reanalysis_study(db, SEED_DOCTOR)

    # el estado cambió solo por change_study_state: cada paso quedó en el historial
    history = [
        h["to_state"] for h in db.rows("study_state_history") if h["study_id"] == study["id"]
    ]
    assert history[-4:] == [
        "EnViajeACorea",
        "EnElAreaDeBioinformatica",
        "EnAnalisisPorUnBioinformatico",
        "ResultadoDisponible",
    ]
    # los datos crudos, el análisis con su PDF (de verdad un PDF, en el storage) y el bioinformático
    assert [r["study_id"] for r in db.rows("raw_data")] == [study["id"]]
    analysis = next(a for a in db.rows("analyses") if a["study_id"] == study["id"])
    assert analysis["outcome"] == "Negativo" and analysis["finished_at"]
    assert db.storage.files["study-results"][analysis["result_pdf_path"]].startswith(b"%PDF-")
    assert analysis["bioinformatician_id"] == user_id(db, "seed.bioinformatico@example.com")


def test_the_reanalysis_has_genes_left_to_analyze(db):
    """Con el simulador de APIGen los genes de cualquier otra patología son [GLA]: el estudio no
    los pidió, así que el reanálisis tiene un gen pendiente."""
    seed.run(with_filler=False)
    study = reanalysis_study(db, SEED_DOCTOR)
    doctor = user_id(db, SEED_DOCTOR)
    repository = BioinformaticsRepository(db)
    service = BioinformaticsService(repository, ApigenSimulador())

    preview = service.preview_reanalysis(study["id"], doctor, "GAUCHER")

    assert preview.pending_genes == ["GLA"] and preview.can_request
    assert "GLA" not in preview.analyzed_genes
    assert set(preview.analyzed_genes) == set(seed.REANALYSIS_GENES)


def test_the_seed_sends_no_notice_to_the_bioinformaticians(db, monkeypatch):
    sent = []
    monkeypatch.setattr(notifications, "obtener_servicio", lambda: sent.append("obtuvo servicio"))

    seed.run(with_filler=False)

    assert sent == []
    # y los avisos originales quedaron en su lugar
    assert bioinformatics_service.notify_raw_data_available.__module__.endswith("notifications")


def test_reset_removes_the_files_of_the_storage_and_the_reanalysis_of_its_owner_only(db):
    seed.run(with_filler=False)
    seed.run(with_filler=False, owner="santi")
    mine = reanalysis_study(db, SANTI_DOCTOR)
    shared = reanalysis_study(db, SEED_DOCTOR)
    db.table("reanalysis_requests").insert(
        {"id": 1, "study_id": mine["id"], "status": "PendingDefinition"}
    ).execute()
    paths = {bucket: dict(files) for bucket, files in db.storage.files.items()}
    assert len(paths["study-results"]) == 2 and len(paths["study-raw-data"]) == 2
    own_pdf = next(a for a in db.rows("analyses") if a["study_id"] == mine["id"])["result_pdf_path"]

    seed.reset(owner="santi")

    assert [a["study_id"] for a in db.rows("analyses")] == [shared["id"]]
    assert [r["study_id"] for r in db.rows("raw_data")] == [shared["id"]]
    assert db.rows("reanalysis_requests") == []
    assert own_pdf not in db.storage.files["study-results"]
    assert (
        len(db.storage.files["study-results"]) == 1 and len(db.storage.files["study-raw-data"]) == 1
    )
    assert not [u for u in db.rows("users") if u["email"].startswith("seed.santi.")]


def test_dry_run_with_the_external_accounts_reads_them_and_writes_nothing(db, monkeypatch, capsys):
    real_accounts(db)
    monkeypatch.setenv("SEED_JOEL_EMAIL", REAL_JOEL)
    monkeypatch.setenv("SEED_DOCTOR_EMAIL", REAL_DOCTOR)
    before = filled(db)
    files = copy.deepcopy(db.storage.files)

    seed.dry_run(owner="santi")
    seed.dry_run(owner="santi", with_reset=True)
    output = capsys.readouterr().out

    assert filled(db) == before and db.storage.files == files
    assert REAL_JOEL in output and REAL_DOCTOR in output
    assert "seed.santi.bioinformatico@example.com" in output
    assert "Joel Martínez (existing patient): 4 of 4 would be created" in output
