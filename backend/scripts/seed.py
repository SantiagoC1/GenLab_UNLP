"""Demo data for development and for the walkthrough of the oral defense (task T3).

Usage (from the repo root): `make seed`, or `make seed ARGS="--reset --retime"`.
Without Docker, from `backend/`:
`python -m scripts.seed [--owner NAME] [--reset] [--dry-run] [--retime] [--without-filler]`.

Namespaces (`--owner`): the demo data is shared by the whole team, so each member can load and
remove their own copy without touching the others'. With `--owner santi` the accounts are
`seed.santi.<name>@example.com` (doctor: `seed.santi.medico@`), every study is requested by that
doctor, every patient is registered by that doctor, the patients get DNIs of their own and the
coupons their own codes (`CUP-S<slot><n>`). `--reset --owner santi` removes only those rows.
Without `--owner` the owner is `shared` and nothing changes: the accounts `seed.<name>@`, the
coupons CUP-0901 and CUP-0902. The reset never deletes by the generic prefix `seed.`: it deletes
the studies of the doctor(s) of the owner, their patients, their coupons and the exact list of
their accounts. `--dry-run` prints what would be created or removed and writes nothing.

Joel (the patient of the walkthrough) and the doctor who sees his studies can be real accounts:
  * `SEED_JOEL_EMAIL` set: the seed finds Joel through that account (`patients.account_user_id`)
    and uses that patient for his studies and his coupon. The account and its patient must
    exist: the seed never creates, relinks or modifies them, and stops with a message if they do
    not. Without it, it keeps looking for the patient by DNI and then by `joel.martinez@`.
  * `SEED_DOCTOR_EMAIL` set: that doctor (an existing `medico_tratante` account) is the one who
    requests Joel's studies, so he sees them in his list. The rest of the studies keep the doctor
    of the owner. As those studies do not hang from the doctor of the owner, each one gets a mark
    in `audit_log` (entity `estudio`, action `seed`, written by the doctor of the owner): the
    seed and the reset find them by that mark and never touch the other studies of that doctor.
Joel's 4th study goes to Resultado disponible through the real services of the bioinformatics
module (raw data, analysis, result PDF) and its genes do not include GLA, so the reanalysis has a
gene left to analyze (see `analyze_and_publish_result`).

Batches (lotes) are shared by the whole project and the seed never touches them: it moves the
studies through `change_study_state` (which does not read or write `studies.batch_id`) and never
calls the delivery of the central laboratory, the only thing that assigns a study to the open
batch. So a seed study is never added to a batch, nor closes one, whoever the owner is.

Besides the walkthrough studies it loads 30 "filler" studies (see `seed_timeline.py`) so the
management dashboard has months of history to show. They belong to their own doctor and patients
(accounts `seed.relleno.*`), they never end in a state that a tray of the demo lists, and they have
no appointment. `--retime` rewrites the dates of the filler studies and of the seed studies that
are not part of the live walkthrough (the history of states, the budgets, the payments and the
coverages, never an appointment) from a fixed plan, so the dashboard shows real spread. It can be
run as many times as needed: the same day it gives the same dates. `--without-filler` skips them.

It writes to Supabase through the real repositories and services, always with the Supabase
implementations (even if `DEV_AUTH=true`). Every state change goes through `change_study_state`:
the state is never written directly, so each one leaves its row in `study_state_history`.

It is idempotent: a seed study that already exists is skipped. If a run stops halfway, run it
again with `--reset`. `--reset` only removes the rows the seed created for that owner (the
studies requested by its doctor(s), their patients, their coupons, the audit entries, notices and
invoices that hang from them and their accounts). It never truncates a table and never touches the
reused patient or anything else.

The coupons (Exoma Care) are always used through their SIMULATOR here, never through the real
client. If `INTEGRACION_CUPONES` is `real` the seed refuses to run (also with `--reset`): the real
coupons module gives one coupon per patient and group in total, so the seed would use them up.

The obras sociales (Grupo 9) work in two ways:
  * `simulador` (default): the coverages are created through the services (the patient chooses the
    obra social by its id and the administrative user answers), the same way the screens do.
  * `real`: the seed resolves OSDE by its RNOS code with ONE read-only GET to the real listing and
    stores the coverages directly, with no request, no external id and no URLs. Nothing is
    created in the real module: the adapter the services get raises on any write. A coverage
    without URLs is answered here only, and without an external id the "update state" action and
    the demand skip the module (the services already handle it).

Environment:
  SEED_PASSWORD     password of the seed accounts (if empty, a random one is printed once)
  SEED_ADMIN_EMAIL  e-mail of an existing administrative user (one that can log in: the login
                    sends a code by mail). Default: the seed account seed.administrativo@
  SEED_JOEL_EMAIL   e-mail of the existing patient Joel Martínez (default joel.martinez@example.com)
"""

import argparse
import contextlib
import os
import re
import secrets
import sys
import unicodedata
import zlib
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from app.core.config import get_settings
from app.core.enums import EstadoEstudio as E
from app.core.enums import Rol
from app.core.errors import BusinessRuleError
from app.core.supabase_tables import table
from app.database import supabase_admin
from app.integrations.apigen import ApigenSimulador
from app.integrations.avisos import AvisosSimulador
from app.integrations.cupones import CuponesSimulador
from app.integrations.obras_sociales import (
    ObraSocial,
    ObrasSocialesError,
    ObrasSocialesIntegracion,
    ObrasSocialesNoDisponible,
    ObrasSocialesReal,
    ObrasSocialesSimulador,
    Solicitud,
)
from app.modules.acceso import repository as users_repository
from app.modules.acceso import service as access_service
from app.modules.bioinformatica import service as bioinformatics_service
from app.modules.bioinformatica.repository import (
    RAW_DATA_BUCKET,
    RESULTS_BUCKET,
    BioinformaticsRepository,
)
from app.modules.bioinformatica.schemas import CompleteAnalysisRequest
from app.modules.bioinformatica.service import BioinformaticsService
from app.modules.consulta_medica import repository as patient_repository
from app.modules.consulta_medica import service as study_service
from app.modules.cupones.repositorio import Cupon
from app.modules.cupones.repositorio_supabase import RepositorioCuponesSupabase
from app.modules.presupuesto_pago.autorizacion import AutorizacionServicio
from app.modules.presupuesto_pago.paciente import PacienteServicio, importe_con_descuento
from app.modules.presupuesto_pago.repositorio import (
    Cobertura,
    CuponAplicado,
    RepositorioEstudios,
)
from app.modules.presupuesto_pago.repositorio_supabase import RepositorioEstudiosSupabase
from app.modules.presupuesto_pago.servicio import PresupuestoServicio
from app.modules.turnos import reglas
from app.modules.turnos.remuestreos import RepositorioRemuestreosSupabase
from app.modules.turnos.repositorio_supabase import RepositorioTurnosSupabase
from app.modules.turnos.servicio import TurnosServicio
from scripts import seed_timeline as timeline

SEED_PREFIX = "seed."
DOMAIN = "example.com"
SHARED = "shared"
JOEL_DNI = "40123456"
GENES = ["GLA", "GBA", "GAA", "IDUA", "IDS", "NPC1", "NPC2", "ARSA"]
# Coupons of the seed: the 1st is Vigente and goes to Joel, the 2nd was used by the study paid
# with Mercado Pago.
# Acción de la marca en `audit_log` de los estudios que el seed pide con un médico ajeno al owner.
SEED_MARK = "seed"
COUPON_FOR_JOEL = ("CUP-0901", 20)
COUPON_USED = ("CUP-0902", 10)
SEED_COUPONS = (COUPON_FOR_JOEL[0], COUPON_USED[0])
# Audit entities whose `entity_id` is a patient id (the `estudio` ones hold a study id).
PATIENT_AUDIT_ENTITIES = ("paciente", "familiares", "historia_clinica")
# The obra social of the coverages: OSDE, by name in the simulator and by its RNOS code in the
# real module.
OBRA_SOCIAL = "OSDE"
OBRA_SOCIAL_RNOS = "4-0080-0"
# From Listo para retirar on, the states are reached one after the other.
# Every table with a foreign key to `studies`, in the order the reset deletes their rows (before the
# studies themselves). Some would go with the study anyway (`on delete cascade` or `set null`), but
# the ones without it block the delete: payments, appointments, samples, resamplings, raw_data
# and analyses. `study_genes` goes before `analyses` because it points to them, and `invoices` before `payments`. A test reads
# `supabase/schema.sql` and fails if a table references `studies` and is not in this list: add it
# here, in the right place, when a new table does.
STUDY_DEPENDENTS = (
    "notifications",
    "study_genes",
    "study_pathologies",
    "study_state_history",
    "resamplings",
    "samples",
    "appointments",
    "invoices",
    "payments",
    "authorizations",
    "budgets",
    "raw_data",
    "reanalysis_requests",
    "analyses",
)
LOGISTICS_CHAIN = [
    E.LISTO_PARA_RETIRAR,
    E.EN_CAMINO_AL_LABORATORIO_CENTRAL,
    E.EN_LABORATORIO_CENTRAL,
    E.EN_VIAJE_A_COREA,
    E.EN_EL_AREA_DE_BIOINFORMATICA,
    E.EN_ANALISIS_POR_UN_BIOINFORMATICO,
    E.RESULTADO_DISPONIBLE,
]


@dataclass(frozen=True)
class Namespace:
    """Who owns a copy of the demo data. `shared` is the original one; any other owner gets its
    own accounts, DNIs and coupon codes, so two owners never share a row."""

    owner: str = SHARED

    @property
    def shared(self) -> bool:
        return self.owner == SHARED

    @property
    def slot(self) -> int:
        """A number from 0 to 999 that depends only on the owner: it makes the DNIs and the
        coupon codes of each owner different."""
        return zlib.crc32(self.owner.encode()) % 1000

    def email(self, name: str) -> str:
        return email_of(name, self.owner)

    @property
    def doctor_email(self) -> str:
        return self.email("medico")

    @property
    def admin_email(self) -> str:
        return self.email("administrativo")

    @property
    def coupon_for_joel(self) -> tuple[str, int]:
        if self.shared:
            return COUPON_FOR_JOEL
        return (f"CUP-S{self.slot:03d}1", COUPON_FOR_JOEL[1])

    @property
    def coupon_used(self) -> tuple[str, int]:
        if self.shared:
            return COUPON_USED
        return (f"CUP-S{self.slot:03d}2", COUPON_USED[1])

    @property
    def coupons(self) -> tuple[str, str]:
        return (self.coupon_for_joel[0], self.coupon_used[0])

    def dni(self, base: str) -> str:
        """The DNI of a seed patient for this owner. Joel's one is a real patient that every
        owner reuses; the others are `10_000_000 + slot * 1000 + n`."""
        if self.shared or base == JOEL_DNI:
            return base
        number = int(base)
        local = number % 1000 + (100 if number >= timeline.FILLER_DNI_BASE else 0)
        return str(10_000_000 + self.slot * 1000 + local)

    def doctor_emails(self) -> list[str]:
        """The doctors whose studies and patients belong to this owner."""
        emails = [self.doctor_email]
        if self.shared:
            emails.append(self.email("relleno.medico"))
        return emails

    def account_emails(self) -> list[str]:
        """The exact list of accounts of this owner (the reset deletes these and no others).
        Joel's account is never one of them and neither is `SEED_ADMIN_EMAIL`."""
        names = ["administrativo", "bioinformatico", "relleno.pacientes"]
        names += [f"{first} {last}" for key, first, last, _, _ in PLAN if key != "joel"]
        return [*self.doctor_emails(), *(self.email(name) for name in names)]


# Names an owner cannot take: they would collide with an account of `shared`.
RESERVED_OWNERS = {SHARED, "medico", "administrativo", "relleno"}


def parse_owner(name: str) -> str:
    """The owner as the e-mails and the codes use it: lower case, letters and digits."""
    owner = name.strip().lower()
    if not re.fullmatch(r"[a-z][a-z0-9]{1,19}", owner):
        raise ValueError("the owner must be 2 to 20 lower case letters or digits, like 'santi'")
    taken = RESERVED_OWNERS | {_plain(first) for _, first, *_ in PLAN}
    if owner in taken and owner != SHARED:
        raise ValueError(f"the owner '{owner}' is reserved, choose another name")
    return owner


@dataclass
class Context:
    now: datetime
    password: str
    doctor: dict
    admin: dict
    ns: Namespace
    pathology_id: int
    studies: RepositorioEstudios
    turnos: RepositorioTurnosSupabase
    service: TurnosServicio
    budgets: PresupuestoServicio
    authorizations: AutorizacionServicio
    pacientes: PacienteServicio
    coupons: RepositorioCuponesSupabase
    # Only with the real obras sociales module: the insurer, resolved by its RNOS code.
    insurer: ObraSocial | None = None
    patients: dict[str, dict] = field(default_factory=dict)
    # Con SEED_JOEL_EMAIL: el paciente de esa cuenta. Con SEED_DOCTOR_EMAIL: ese médico.
    joel_patient: dict | None = None
    joel_doctor: dict | None = None
    # Quien hace el análisis del estudio de reanálisis y el servicio de bioinformática.
    bioinformatician: dict | None = None
    bioinformatics: BioinformaticsService | None = None


# --- accounts, patients and studies ---------------------------------------------------------


def _plain(name: str) -> str:
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return plain.lower().replace(" ", ".")


def email_of(name: str, owner: str = SHARED) -> str:
    """The e-mail of a seed account: `seed.` (and `<owner>.` unless it is `shared`) and the name
    without accents or spaces."""
    middle = "" if owner == SHARED else f"{owner}."
    return f"{SEED_PREFIX}{middle}{_plain(name)}@{DOMAIN}"


def ensure_account(email: str, role: Rol, first: str, last: str, password: str) -> dict:
    existing = users_repository.find_by_email(email)
    if existing is not None:
        return existing
    return access_service.create_account(
        {
            "role": role.value,
            "email": email,
            "first_name": first,
            "last_name": last,
            "phone": "1155550000",
            **(
                {"license_number": "MP 99999", "specialties": []}
                if role == Rol.MEDICO_TRATANTE
                else {}
            ),
        },
        password,
        must_change_password=False,
    )


def ensure_pathology() -> int:
    rows = table("pathologies").select("id, code").eq("code", "FABRY").limit(1).execute().data
    if rows:
        return rows[0]["id"]
    named = table("pathologies").select("id").ilike("name", "Enfermedad de Fabry").execute().data
    if named:
        return named[0]["id"]
    return (
        table("pathologies")
        .insert({"name": "Enfermedad de Fabry", "code": "FABRY"})
        .execute()
        .data[0]["id"]
    )


def ensure_patient(ctx: Context, key: str, first: str, last: str, dni: str, email: str) -> dict:
    """The patient with that DNI, or the one of that account, or a new one (with its account)."""
    if key == "joel" and ctx.joel_patient is not None:
        # Joel resuelto por la cuenta de SEED_JOEL_EMAIL: no se busca por DNI ni se modifica.
        ctx.patients[key] = {**ctx.joel_patient}
        return ctx.patients[key]
    dni = ctx.ns.dni(dni)
    patient = _patient_by_dni(dni)
    account = users_repository.find_by_email(email)
    if patient is None and account is not None:
        rows = (
            table("patients")
            .select("id, dni, first_name, last_name, account_user_id")
            .eq("account_user_id", account["id"])
            .order("created_at")
            .limit(1)
            .execute()
            .data
        )
        patient = rows[0] if rows else None
    if patient is None:
        if account is None:
            account = ensure_account(email, Rol.PACIENTE, first, last, ctx.password)
        patient = patient_repository.create(
            {
                "account_user_id": account["id"],
                "dni": dni,
                "first_name": first,
                "last_name": last,
                "birth_date": date(1990, 5, 17).isoformat(),
                "sex": "mujer" if first in ("Lucía", "Sofía", "Paula", "Carla") else "hombre",
                "phone": "1155550000",
                "clinical_summary": "Paciente de ejemplo del recorrido de demostración.",
                "suspicion_type": "familiar",
                "registered_by": ctx.doctor["id"],
            },
            [ctx.pathology_id],
            [],
        )
    ctx.patients[key] = {**patient, "account_user_id": patient["account_user_id"]}
    return ctx.patients[key]


def _patient_by_dni(dni: str) -> dict | None:
    rows = (
        table("patients")
        .select("id, dni, first_name, last_name, account_user_id, registered_by")
        .eq("dni", dni)
        .limit(1)
        .execute()
        .data
    )
    return rows[0] if rows else None


def requester_of(ctx: Context, patient: dict) -> dict:
    """El médico que pide los estudios de ese paciente: el de SEED_DOCTOR_EMAIL para Joel si
    está definido, y el del owner para todos los demás."""
    joel = ctx.patients.get("joel")
    if ctx.joel_doctor is not None and joel is not None and patient["id"] == joel["id"]:
        return ctx.joel_doctor
    return ctx.doctor


def marked_study_ids(owner_doctor_ids: list[str]) -> list[int]:
    """Los estudios que el seed pidió con un médico ajeno al owner, marcados en `audit_log`."""
    if not owner_doctor_ids:
        return []
    rows = (
        table("audit_log")
        .select("entity_id")
        .eq("entity", "estudio")
        .eq("action", SEED_MARK)
        .in_("changed_by", owner_doctor_ids)
        .execute()
        .data
    )
    return [int(row["entity_id"]) for row in rows]


def mark_as_seed(ctx: Context, study_id: int) -> None:
    """Marca un estudio pedido por un médico ajeno al owner, para encontrarlo después sin tocar
    los demás estudios de ese médico."""
    table("audit_log").insert(
        {
            "entity": "estudio",
            "entity_id": str(study_id),
            "action": SEED_MARK,
            "changed_by": ctx.doctor["id"],
            "details": {"owner": ctx.ns.owner},
        }
    ).execute()


def seed_studies_of(ctx: Context, patient: dict, doctor: dict | None = None) -> list[dict]:
    """Los estudios de este paciente que pidió el médico del seed (o el indicado), del más viejo
    al más nuevo. Si lo pidió el médico de SEED_DOCTOR_EMAIL, solo los que el seed marcó."""
    doctor = doctor or requester_of(ctx, patient)
    rows = (
        table("studies")
        .select("id, state")
        .eq("patient_id", patient["id"])
        .eq("requested_by", doctor["id"])
        .order("id")
        .execute()
        .data
    )
    if ctx.joel_doctor is not None and doctor["id"] == ctx.joel_doctor["id"]:
        marked = set(marked_study_ids([ctx.doctor["id"]]))
        rows = [row for row in rows if row["id"] in marked]
    return rows


def create_study(
    ctx: Context,
    patient: dict,
    doctor: dict | None = None,
    gene_count: int = len(GENES),
    genes: list[str] | None = None,
) -> int:
    names = genes if genes is not None else GENES[:gene_count]
    rows = [{"gene": gene, "origin": "patologia"} for gene in names]
    row = {
        "patient_id": patient["id"],
        "requested_by": (doctor or requester_of(ctx, patient))["id"],
        "secondary_findings": False,
        "pompe_urgent": False,
    }
    return patient_repository.create_study(row, [ctx.pathology_id], rows)["id"]


# --- stages of the flow (each one goes through the real services) --------------------------


def issue_budget(ctx: Context, study_id: int, patient: dict) -> None:
    ctx.budgets.emitir(study_id, ctx.admin["id"])


def choose_coverage(ctx: Context, study_id: int, patient: dict) -> None:
    """The patient chooses the obra social by its id: the service asks the module (its simulator)
    for the request and keeps its id and its URLs, like the screen does.

    With the real module nothing is requested: the coverage is stored directly, without external
    id and URLs, so no write ever reaches the real service."""
    if ctx.insurer is not None:
        ctx.studies.guardar_cobertura(
            study_id,
            Cobertura(
                obra_social=ctx.insurer.nombre,
                porcentaje=round(ctx.insurer.porcentaje),
                elegida_en=ctx.now,
                obra_social_id=ctx.insurer.id,
            ),
        )
        return
    osde = next(o for o in ctx.pacientes.listar_obras_sociales() if o.nombre == OBRA_SOCIAL)
    ctx.pacientes.elegir_cobertura(_contact(patient), study_id, obra_social_id=osde.id)


def coverage_authorized(ctx: Context, study_id: int, patient: dict) -> None:
    choose_coverage(ctx, study_id, patient)
    ctx.authorizations.registrar_respuesta(study_id, "Autorizado", None, ctx.admin["id"])


def coverage_rejected(ctx: Context, study_id: int, patient: dict) -> None:
    choose_coverage(ctx, study_id, patient)
    ctx.authorizations.registrar_respuesta(
        study_id, "Rechazado", "La obra social no cubre el estudio.", ctx.admin["id"]
    )


def pay_privately(ctx: Context, study_id: int, patient: dict) -> None:
    """The simulated private payment: state first, then the entry of the financial record."""
    estudio = ctx.studies.cambiar_estado(study_id, E.PAGADO, ctx.now, patient["account_user_id"])
    ctx.studies.registrar_asiento(estudio, estudio.presupuesto_importe_usd, "simulado", ctx.now)


def pay_with_mercadopago(ctx: Context, study_id: int, patient: dict) -> None:
    """One approved payment in 3 installments, with the coupon applied before dividing.

    The installments are managed by Mercado Pago: the platform keeps the plan (installments,
    installment_amount) and the payment id, with no state per installment.
    """
    code, discount = ctx.ns.coupon_used
    original = ctx.studies.obtener(study_id).presupuesto_importe_usd
    amount_usd = importe_con_descuento(original, discount)
    ctx.studies.guardar_cupon_aplicado(study_id, CuponAplicado(code, discount))
    ctx.coupons.marcar_usado(code)
    charged = (Decimal(amount_usd) * Decimal(str(get_settings().mercadopago_usd_rate))).quantize(
        Decimal("0.01"), ROUND_HALF_UP
    )
    installment = (charged / 3).quantize(Decimal("0.01"), ROUND_HALF_UP)
    estudio = ctx.studies.obtener(study_id)
    ctx.studies.registrar_asiento(
        estudio,
        amount_usd,
        "mercadopago_credit_card",
        ctx.now,
        code,
        3,
        float(installment),
        f"SEED-MP-{study_id}",
    )
    ctx.studies.cambiar_estado(study_id, E.PAGADO, ctx.now, patient["account_user_id"])


def book(ctx: Context, study_id: int, patient: dict) -> None:
    """Books the first free appointment from tomorrow on, in the extraction lab 1."""
    contact = ctx.studies.obtener(study_id).contacto_paciente
    for day in range(1, reglas.HORIZONTE_DIAS):
        for start in reglas.turnos_del_dia(
            ctx.now.astimezone(reglas.ARG).date() + timedelta(days=day)
        ):
            try:
                ctx.service.reservar(contact, study_id, 1, start, patient["account_user_id"])
                return
            except BusinessRuleError as error:
                if error.code != "turno_ocupado":
                    raise
    raise RuntimeError("No free appointment in the horizon.")


def receive_sample(ctx: Context, study_id: int, patient: dict) -> None:
    ctx.service.recibir_muestra(study_id, 3.5, ctx.admin["id"])


def advance_to(target: E):
    def stage(ctx: Context, study_id: int, patient: dict) -> None:
        position = LOGISTICS_CHAIN.index(target)
        for state in LOGISTICS_CHAIN[1 : position + 1]:
            # Logistics and bioinformatics signals come from outside: no user changes the state.
            study_service.change_study_state(study_id, state, None)

    return stage


def request_resampling(ctx: Context, study_id: int, patient: dict) -> None:
    ctx.service.solicitar_remuestreo_por_administrativo(
        study_id,
        "mala_calidad_de_muestra",
        "La muestra llegó hemolizada a Corea.",
        ctx.admin["id"],
    )


# Genes del estudio de reanálisis: no incluyen GLA. Al completar el análisis la base copia a
# `analysis_genes` los genes del estudio; el reanálisis ofrece los genes de OTRA patología que
# todavía no se analizaron, y con el simulador de APIGen ese gen es GLA (ver Recorrido_demo.md).
REANALYSIS_GENES = ["GBA", "GAA", "IDUA", "IDS", "NPC1"]


@contextlib.contextmanager
def _without_bioinformatics_notices():
    """El seed no manda avisos a los bioinformáticos reales: se anulan los dos avisos del módulo
    mientras se hace el análisis."""
    names = ("notify_raw_data_available", "notify_analysis_result_available")
    originals = {name: getattr(bioinformatics_service, name) for name in names}
    for name in names:
        setattr(bioinformatics_service, name, lambda *args, **kwargs: True)
    try:
        yield
    finally:
        for name, original in originals.items():
            setattr(bioinformatics_service, name, original)


def analyze_and_publish_result(ctx: Context, study_id: int, patient: dict) -> None:
    """De En viaje a Corea a Resultado disponible por los servicios reales del módulo de
    bioinformática: adjunta los datos crudos, toma el análisis y lo completa sin variantes
    (Negativo). El servicio genera el PDF del informe, lo guarda y cambia el estado con
    `change_study_state_atomic`; nunca se escribe el estado directo."""
    service, user = ctx.bioinformatics, ctx.bioinformatician["id"]
    with _without_bioinformatics_notices():
        service.attach_raw_data(
            study_id, user, f"Datos crudos de demostración del estudio {study_id}.\n".encode()
        )
        analysis = service.assign_analysis(study_id, user)
        service.complete_analysis(analysis.id, user, CompleteAnalysisRequest(outcome="Negativo"))


def reach(target: E):
    """Stages from Pagado to a state of the logistics chain."""
    return [pay_privately, book, receive_sample, advance_to(target)]


@dataclass(frozen=True)
class StudyPlan:
    """Un estudio con genes propios (si no, los 8 de siempre) y sus etapas."""

    stages: list
    genes: list[str] | None = None


# What each patient gets: the studies in order. A study is its list of stages.
PLAN = [
    # key, first name, last name, dni, studies
    (
        "joel",
        "Joel",
        "Martínez",
        JOEL_DNI,
        [
            [],  # Creado, no budget: the administrative user issues it in the walkthrough
            [issue_budget],  # Creado with budget: coupon and Mercado Pago in the walkthrough
            # Sample in Korea: the administrative user asks for a resampling in the walkthrough
            [issue_budget, *reach(E.EN_VIAJE_A_COREA)],
            # Resultado disponible con PDF y sin GLA analizado: el médico pide el reanálisis
            StudyPlan(
                [issue_budget, *reach(E.EN_VIAJE_A_COREA), analyze_and_publish_result],
                REANALYSIS_GENES,
            ),
        ],
    ),
    (
        "lucia",
        "Lucía",
        "Fernández",
        "90000001",
        [[issue_budget, choose_coverage], [issue_budget, coverage_rejected]],
    ),
    (
        "sofia",
        "Sofía",
        "Ramírez",
        "90000002",
        [[issue_budget, coverage_authorized], [issue_budget, pay_privately]],
    ),
    (
        "martin",
        "Martín",
        "Gómez",
        "90000003",
        [[issue_budget, pay_with_mercadopago], [issue_budget, pay_privately, book]],
    ),
    (
        "paula",
        "Paula",
        "Ramos",
        "90000004",
        [
            [issue_budget, *reach(E.EN_VIAJE_A_COREA), request_resampling],
            [issue_budget, *reach(E.LISTO_PARA_RETIRAR)],
        ],
    ),
    (
        "diego",
        "Diego",
        "Torres",
        "90000005",
        [
            [issue_budget, *reach(E.EN_CAMINO_AL_LABORATORIO_CENTRAL)],
            [issue_budget, *reach(E.EN_LABORATORIO_CENTRAL)],
        ],
    ),
    (
        "carla",
        "Carla",
        "Núñez",
        "90000006",
        [
            [issue_budget, *reach(E.EN_VIAJE_A_COREA)],
            [issue_budget, *reach(E.EN_EL_AREA_DE_BIOINFORMATICA)],
        ],
    ),
    (
        "hernan",
        "Hernán",
        "Silva",
        "90000007",
        [
            [issue_budget, *reach(E.EN_ANALISIS_POR_UN_BIOINFORMATICO)],
            [issue_budget, *reach(E.RESULTADO_DISPONIBLE)],
        ],
    ),
]


# --- filler studies for the management dashboard --------------------------------------------
# They go through the same repositories and through `change_study_state`, so their history is real;
# `retime` then gives them their dates. No service of the external modules is called.


def ensure_filler_patient(ctx: Context, filler_doctor: dict, account: dict, index: int) -> dict:
    first, last = timeline.FILLER_PATIENTS[index]
    dni = ctx.ns.dni(str(timeline.FILLER_DNI_BASE + index + 1))
    patient = _patient_by_dni(dni)
    if patient is None:
        patient = patient_repository.create(
            {
                "account_user_id": account["id"],
                "dni": dni,
                "first_name": first,
                "last_name": last,
                "birth_date": date(1985 + index % 10, 3, 1 + index).isoformat(),
                "sex": "mujer" if index % 2 == 0 else "hombre",
                "phone": "1155550000",
                "clinical_summary": "Paciente de relleno de los datos de demostración.",
                "suspicion_type": "clinica",
                "registered_by": filler_doctor["id"],
            },
            [ctx.pathology_id],
            [],
        )
    return {**patient, "account_user_id": account["id"]}


def finish_the_whole_way(ctx: Context, study_id: int, account_id: str) -> None:
    """From Pagado or Autorizado to Resultado disponible, with no appointment: the signals of the
    logistics and of the bioinformatics come from outside, no user changes the state."""
    ctx.studies.cambiar_estado(study_id, E.TURNO_SACADO, ctx.now, account_id)
    for state in LOGISTICS_CHAIN:
        study_service.change_study_state(study_id, state, None)


def authorize_directly(ctx: Context, study_id: int, number: int) -> None:
    """The obra social authorized: the whole budget is recorded as invoiced to it, like the
    service does. The coverage is stored directly, with no request in any module."""
    name, percentage = timeline.FILLER_INSURERS[number % len(timeline.FILLER_INSURERS)]
    ctx.studies.guardar_cobertura(
        study_id,
        Cobertura(
            obra_social=name,
            porcentaje=percentage,
            estado="Autorizado",
            elegida_en=ctx.now,
            resuelta_en=ctx.now,
            registrada_por=ctx.admin["id"],
        ),
    )
    study = ctx.studies.cambiar_estado(study_id, E.AUTORIZADO, ctx.now, ctx.admin["id"])
    ctx.studies.registrar_asiento(
        study, study.presupuesto_importe_usd, f"obra_social ({name})", ctx.now
    )


def reject_directly(ctx: Context, study_id: int) -> None:
    ctx.studies.guardar_cobertura(
        study_id,
        Cobertura(
            obra_social=timeline.FILLER_INSURERS[0][0],
            porcentaje=timeline.FILLER_INSURERS[0][1],
            estado="Rechazado",
            motivo_rechazo="La obra social no cubre el estudio.",
            elegida_en=ctx.now,
            resuelta_en=ctx.now,
            registrada_por=ctx.admin["id"],
        ),
    )
    ctx.studies.cambiar_estado(study_id, E.RECHAZADO, ctx.now, ctx.admin["id"])


def pay_filler_with_mercadopago(ctx: Context, study_id: int, account_id: str, number: int) -> None:
    """Like `pay_with_mercadopago`, with a code of the plan that is not a coupon of the module."""
    code, discount = timeline.FILLER_COUPONS[number % len(timeline.FILLER_COUPONS)]
    original = ctx.studies.obtener(study_id).presupuesto_importe_usd
    amount_usd = importe_con_descuento(original, discount)
    ctx.studies.guardar_cupon_aplicado(study_id, CuponAplicado(code, discount))
    charged = (Decimal(amount_usd) * Decimal(str(get_settings().mercadopago_usd_rate))).quantize(
        Decimal("0.01"), ROUND_HALF_UP
    )
    installment = (charged / 3).quantize(Decimal("0.01"), ROUND_HALF_UP)
    ctx.studies.registrar_asiento(
        ctx.studies.obtener(study_id),
        amount_usd,
        "mercadopago_credit_card",
        ctx.now,
        code,
        3,
        float(installment),
        f"SEED-MP-F{study_id}",
    )
    ctx.studies.cambiar_estado(study_id, E.PAGADO, ctx.now, account_id)


def build_filler_study(
    ctx: Context, patient: dict, filler_doctor: dict, plan: timeline.FillerStudy, number: int
) -> None:
    study_id = create_study(ctx, patient, filler_doctor, plan.genes)
    account_id = patient["account_user_id"]
    issue_budget(ctx, study_id, patient)
    kind = plan.kind
    if kind == timeline.WAITING_PAYMENT:
        return
    if kind == timeline.REJECTED:
        reject_directly(ctx, study_id)
    elif kind in (timeline.DONE_INSURER, timeline.INSURER_WAITING):
        authorize_directly(ctx, study_id, number)
    elif kind == timeline.DONE_MERCADOPAGO:
        pay_filler_with_mercadopago(ctx, study_id, account_id, number)
    else:
        pay_privately(ctx, study_id, patient)
    if kind in (timeline.DONE_PRIVATE, timeline.DONE_INSURER, timeline.DONE_MERCADOPAGO):
        finish_the_whole_way(ctx, study_id, account_id)


def seed_filler(ctx: Context) -> tuple[dict, list[tuple[int, timeline.FillerStudy]]]:
    """Loads the filler studies that are missing. Returns their doctor and `(study id, plan)`."""
    # An owner has one doctor only: all its studies and patients hang from it.
    filler_doctor = (
        ctx.doctor
        if not ctx.ns.shared
        else ensure_account(
            ctx.ns.email("relleno.medico"), Rol.MEDICO_TRATANTE, "Relleno", "Médico", ctx.password
        )
    )
    account = ensure_account(
        ctx.ns.email("relleno.pacientes"), Rol.PACIENTE, "Relleno", "Pacientes", ctx.password
    )
    patients: dict[int, dict] = {}
    seen: dict[int, int] = {}
    placed = []
    for number, plan in enumerate(timeline.FILLER_STUDIES):
        if plan.patient not in patients:
            patients[plan.patient] = ensure_filler_patient(
                ctx, filler_doctor, account, plan.patient
            )
        patient = patients[plan.patient]
        order = seen.get(plan.patient, 0)
        seen[plan.patient] = order + 1
        existing = seed_studies_of(ctx, patient, filler_doctor)
        if order < len(existing):
            placed.append((existing[order]["id"], plan))
            continue
        build_filler_study(ctx, patient, filler_doctor, plan, number)
        placed.append((seed_studies_of(ctx, patient, filler_doctor)[order]["id"], plan))
    return filler_doctor, placed


# --- retime: the dates of the seed studies --------------------------------------------------


def retime_study(study_id: int, end_days_ago: int, variation: int, sequence: int, today: date):
    """Rewrites the dates of one study from the plan: the history, the creation, the budget, the
    payments and the coverage. Appointments, samples and resamplings are never touched."""
    history = table("study_state_history").select("id, to_state").eq("study_id", study_id)
    rows = history.order("id").execute().data
    if not rows:
        return
    when = timeline.moments(len(rows), end_days_ago, today, variation, sequence)
    for row, moment in zip(rows, when, strict=True):
        table("study_state_history").update({"changed_at": moment.isoformat()}).eq(
            "id", row["id"]
        ).execute()
    table("studies").update(
        {"created_at": when[0].isoformat(), "state_changed_at": when[-1].isoformat()}
    ).eq("id", study_id).execute()
    issued = (when[0] + timeline.BUDGET_DELAY).isoformat()
    table("budgets").update({"issued_at": issued}).eq("study_id", study_id).execute()
    closing = next(
        (
            m
            for row, m in zip(rows, when, strict=True)
            if row["to_state"] in ("Pagado", "Autorizado")
        ),
        None,
    )
    if closing is not None:
        table("payments").update({"paid_at": closing.isoformat()}).eq(
            "study_id", study_id
        ).execute()
    answered = next(
        (
            m
            for row, m in zip(rows, when, strict=True)
            if row["to_state"] in ("Autorizado", "Rechazado")
        ),
        None,
    )
    coverage = {"chosen_at": issued}
    if answered is not None:
        coverage["resolved_at"] = answered.isoformat()
    table("authorizations").update(coverage).eq("study_id", study_id).execute()


def retime(ctx: Context, placed: list[tuple[int, timeline.FillerStudy]] | None) -> int:
    """Gives their dates to the filler studies and to the seed studies outside the walkthrough.
    Returns how many studies it retimed."""
    today = timeline.today_in_argentina(ctx.now)
    count = 0
    for sequence, (study_id, plan) in enumerate(placed or []):
        retime_study(study_id, plan.end_days_ago, plan.variation, sequence, today)
        count += 1
    for (key, order), end_days_ago in timeline.RETIMED_DEMO_STUDIES.items():
        patient = ctx.patients.get(key)
        studies = [] if patient is None else seed_studies_of(ctx, patient)
        if order < len(studies):
            retime_study(
                studies[order]["id"],
                end_days_ago,
                timeline.RETIMED_DEMO_VARIATION,
                100 + count,
                today,
            )
            count += 1
    return count


def create_coupons(ctx: Context) -> None:
    """Coupons held by the seed doctor: one Vigente for Joel and one for the study paid with
    Mercado Pago (marked as used when that study is paid). They exist before the studies."""
    mine = ctx.ns.coupons
    existing = {c.codigo for c in ctx.coupons.listar() if c.codigo in mine}
    new = [
        Cupon(code, discount, "Vigente", ctx.now)
        for code, discount in (ctx.ns.coupon_for_joel, ctx.ns.coupon_used)
        if code not in existing
    ]
    ctx.coupons.guardar_nuevos(new)
    doctor_email = ctx.doctor["email"]
    ctx.coupons.asignar_a_medico(list(mine), doctor_email)


def give_coupons(ctx: Context) -> None:
    ctx.coupons.asignar_a_paciente(ctx.ns.coupon_for_joel[0], _contact(ctx.patients["joel"]))
    ctx.coupons.asignar_a_paciente(ctx.ns.coupon_used[0], _contact(ctx.patients["martin"]))


def _contact(patient: dict) -> str:
    return users_repository.find_by_id(patient["account_user_id"])["email"]


# --- reset: only the rows of one owner ---------------------------------------------------


@dataclass
class Step:
    """One deletion of the reset: the rows of `table` whose `column` is one of `values` (and that
    match `eq`). `action` is `delete`, `detach` (set `column` to null), `account` (delete the
    Supabase Auth account, `values` are user ids) or `storage` (remove the files, `table` is the
    bucket and `values` the paths)."""

    action: str
    table: str
    column: str
    values: list
    eq: dict = field(default_factory=dict)

    def query(self):
        query = table(self.table).select(self.column)
        for column, value in self.eq.items():
            query = query.eq(column, value)
        return query.in_(self.column, self.values)

    def count(self) -> int:
        if self.action in ("account", "storage") or not self.values:
            return len(self.values)
        return len(self.query().execute().data)

    def run(self) -> None:
        if not self.values:
            return
        if self.action == "account":
            for user_id in self.values:
                supabase_admin.auth.admin.delete_user(user_id)
            return
        if self.action == "storage":
            supabase_admin.storage.from_(self.table).remove(self.values)
            return
        query = table(self.table)
        query = query.delete() if self.action == "delete" else query.update({self.column: None})
        for column, value in self.eq.items():
            query = query.eq(column, value)
        query.in_(self.column, self.values).execute()


def plan_reset(ns: Namespace) -> list[Step]:
    """What `--reset` removes for this owner, in the order it removes it. It only reads.

    The rows are found by what they hang from (the doctor(s) of the owner, the coupon codes of the
    owner, the exact list of its accounts), never by a generic prefix: another owner's rows are
    never in the list."""
    doctors = [d for d in map(users_repository.find_by_email, ns.doctor_emails()) if d]
    doctor_ids = [d["id"] for d in doctors]
    # Los estudios del médico del owner y los que el seed pidió con un médico ajeno (marcados).
    study_ids = sorted(
        {*_ids_of("studies", "requested_by", doctor_ids), *marked_study_ids(doctor_ids)}
    )
    files = _files_of(study_ids)
    patient_ids = _ids_of("patients", "registered_by", doctor_ids)
    accounts = [a for a in map(users_repository.find_by_email, ns.account_emails()) if a]
    user_ids = [a["id"] for a in accounts]
    codes = list(ns.coupons)
    coupon_ids = [c["id"] for c in table("coupons").select("id").in_("code", codes).execute().data]
    steps = [Step("delete", name, "study_id", study_ids) for name in STUDY_DEPENDENTS]
    # The audit log has no foreign key to the studies: it is found by entity, and by who wrote it
    # (an entry of an owner's account would block the delete of the account).
    steps.append(
        Step("delete", "audit_log", "entity_id", [str(i) for i in study_ids], {"entity": "estudio"})
    )
    for entity in PATIENT_AUDIT_ENTITIES:
        steps.append(
            Step(
                "delete",
                "audit_log",
                "entity_id",
                [str(i) for i in patient_ids],
                {"entity": entity},
            )
        )
    steps.append(Step("delete", "audit_log", "changed_by", user_ids))
    steps.append(Step("delete", "studies", "id", study_ids))
    # Los archivos del storage (datos crudos y PDF de resultado) van después de borrar las filas.
    steps.extend(Step("storage", bucket, "path", paths) for bucket, paths in files.items())
    # A payment that is not part of the seed (a manual test) may reference a seed coupon: it is
    # kept, with its `coupon_code`, and only the link to the coupon is removed.
    steps.append(Step("detach", "payments", "coupon_id", coupon_ids))
    steps.append(Step("detach", "coupons", "patient_id", patient_ids))
    steps.append(Step("delete", "coupons", "code", codes))
    steps.append(Step("delete", "patients", "id", patient_ids))
    steps.append(Step("delete", "notifications", "user_id", user_ids))
    steps.append(Step("account", "users", "id", user_ids))
    return steps


def _files_of(study_ids: list[int]) -> dict[str, list[str]]:
    """Los archivos del storage de esos estudios, por bucket."""
    if not study_ids:
        return {}
    raw = table("raw_data").select("file_path").in_("study_id", study_ids).execute().data
    results = table("analyses").select("result_pdf_path").in_("study_id", study_ids).execute().data
    return {
        RAW_DATA_BUCKET: [r["file_path"] for r in raw if r.get("file_path")],
        RESULTS_BUCKET: [r["result_pdf_path"] for r in results if r.get("result_pdf_path")],
    }


def _ids_of(name: str, column: str, doctor_ids: list[str]) -> list:
    if not doctor_ids:
        return []
    rows = table(name).select("id").in_(column, doctor_ids).execute().data
    return [row["id"] for row in rows]


def reset(owner: str = SHARED, dry_run: bool = False) -> None:
    exigir_simuladores()
    ns = Namespace(owner)
    steps = plan_reset(ns)
    if dry_run:
        print(f"seed (dry-run): --reset of the owner '{owner}' would remove:")
        for step in steps:
            if step.count():
                print(f"  {step.action:<7} {step.count():>4}  {step.table}.{step.column}")
        print("seed (dry-run): nothing was written.")
        return
    for step in steps:
        step.run()
    print(f"seed: the rows of the owner '{owner}' were removed.")


# --- main ---------------------------------------------------------------------------------


def build_context(password: str, ns: Namespace) -> Context:
    estudios = RepositorioEstudiosSupabase()
    turnos = RepositorioTurnosSupabase()
    avisos = AvisosSimulador()
    # Always the simulators of the external modules (see the top of the file).
    obras_sociales: ObrasSocialesIntegracion = (
        ObrasSocialesSoloLectura(ObrasSocialesReal())
        if obras_sociales_reales()
        else ObrasSocialesSimulador()
    )
    cupones = RepositorioCuponesSupabase()
    now = datetime.now(UTC)
    doctor = ensure_account(ns.doctor_email, Rol.MEDICO_TRATANTE, "Ana", "Pérez", password)
    admin = ensure_account(
        os.environ.get("SEED_ADMIN_EMAIL") or ns.admin_email,
        Rol.ADMINISTRATIVO_LABORATORIO,
        "Marta",
        "Díaz",
        password,
    )
    bioinformatician = ensure_account(
        ns.email("bioinformatico"), Rol.BIOINFORMATICO, "Bruno", "Gómez", password
    )
    ctx = Context(
        now=now,
        password=password,
        doctor=doctor,
        admin=admin,
        ns=ns,
        pathology_id=ensure_pathology(),
        studies=estudios,
        turnos=turnos,
        service=TurnosServicio(
            turnos,
            estudios,
            avisos,
            now.astimezone(reglas.ARG),
            RepositorioRemuestreosSupabase(),
        ),
        budgets=PresupuestoServicio(estudios, avisos),
        authorizations=AutorizacionServicio(estudios, avisos, obras_sociales),
        pacientes=PacienteServicio(estudios, obras_sociales, avisos, CuponesSimulador(), cupones),
        coupons=cupones,
        bioinformatician=bioinformatician,
        bioinformatics=build_bioinformatics(),
    )
    return ctx


def build_bioinformatics() -> BioinformaticsService:
    """El servicio real de bioinformática con la base real y el simulador de APIGen (el seed
    siempre usa simuladores de los módulos externos)."""
    return BioinformaticsService(BioinformaticsRepository(supabase_admin), ApigenSimulador())


class ObrasSocialesSoloLectura(ObrasSocialesIntegracion):
    """The real obras sociales module for the seed: it only reads.

    Every method that writes in the real module raises, so a mistake in the seed can never create
    or resolve a request there."""

    def __init__(self, lector: ObrasSocialesIntegracion):
        self._lector = lector

    def listar_obras_sociales(self, por_pagina: int = 100, buscar: str | None = None):
        return self._lector.listar_obras_sociales(por_pagina, buscar)

    def consultar_estado(self, solicitud_id: str) -> Solicitud:
        return self._lector.consultar_estado(solicitud_id)

    @staticmethod
    def _prohibido(*args, **kwargs):
        raise RuntimeError("the seed must not write in the real obras sociales module")

    def crear_solicitud(self, *args, **kwargs):
        return self._prohibido()

    def autorizar(self, *args, **kwargs):
        return self._prohibido()

    def rechazar(self, *args, **kwargs):
        return self._prohibido()

    def cargar_demanda(self, *args, **kwargs):
        return self._prohibido()

    def autorizar_demanda(self, *args, **kwargs):
        return self._prohibido()

    def rechazar_demanda(self, *args, **kwargs):
        return self._prohibido()


def obras_sociales_reales() -> bool:
    return get_settings().integracion_obras_sociales == "real"


def resolver_obra_social(obras_sociales: ObrasSocialesIntegracion) -> ObraSocial:
    """OSDE by its RNOS code: one read-only GET to the listing. Stops with a clear message."""
    try:
        listado = obras_sociales.listar_obras_sociales()
    except (ObrasSocialesNoDisponible, ObrasSocialesError):
        sys.exit(
            "seed: the real obras sociales module could not be read (listing). Check "
            "OBRAS_SOCIALES_URL and OBRAS_SOCIALES_APIKEY and try again. Nothing was changed."
        )
    for obra_social in listado:
        if obra_social.rnos == OBRA_SOCIAL_RNOS:
            return obra_social
    sys.exit(
        f"seed: the real obras sociales listing has no insurer with RNOS code {OBRA_SOCIAL_RNOS} "
        f"({OBRA_SOCIAL}); {len(listado)} insurers were listed. Nothing was changed."
    )


def resolver_cuentas_externas() -> tuple[dict | None, dict | None]:
    """El paciente de SEED_JOEL_EMAIL y el médico de SEED_DOCTOR_EMAIL, o None si no se definió.

    Solo lee. Si una cuenta o su paciente no existen, se detiene antes de escribir nada: el seed
    nunca crea, revincula ni modifica una cuenta o un paciente que ya existen."""
    patient = doctor = None
    joel_email = os.environ.get("SEED_JOEL_EMAIL")
    if joel_email:
        account = users_repository.find_by_email(joel_email)
        if account is None:
            sys.exit(
                f"seed: SEED_JOEL_EMAIL ({joel_email}) has no account. Create it (or log in once) "
                "and run it again. Nothing was changed."
            )
        rows = (
            table("patients")
            .select("id, dni, first_name, last_name, account_user_id")
            .eq("account_user_id", account["id"])
            .order("created_at")
            .limit(1)
            .execute()
            .data
        )
        if not rows:
            sys.exit(
                f"seed: the account {joel_email} has no patient. Register the patient first: the "
                "seed does not create it for an account that already exists. Nothing was changed."
            )
        patient = rows[0]
    doctor_email = os.environ.get("SEED_DOCTOR_EMAIL")
    if doctor_email:
        doctor = users_repository.find_by_email(doctor_email)
        if doctor is None or doctor.get("role") != Rol.MEDICO_TRATANTE.value:
            sys.exit(
                f"seed: SEED_DOCTOR_EMAIL ({doctor_email}) is not an existing treating doctor "
                "account (role medico_tratante). Nothing was changed."
            )
    return patient, doctor


def exigir_dnis_libres(ns: Namespace) -> None:
    """Stops, before writing anything, if a DNI of this owner already belongs to a patient that
    another doctor registered: two owners with the same slot would mix their patients."""
    if ns.shared:
        return
    doctor = users_repository.find_by_email(ns.doctor_email)
    mine = {ns.dni(dni) for _, _, _, dni, _ in PLAN if dni != JOEL_DNI}
    mine |= {
        ns.dni(str(timeline.FILLER_DNI_BASE + i + 1)) for i in range(len(timeline.FILLER_PATIENTS))
    }
    rows = table("patients").select("dni, registered_by").in_("dni", sorted(mine)).execute().data
    taken = [r["dni"] for r in rows if doctor is None or r["registered_by"] != doctor["id"]]
    if taken:
        sys.exit(
            f"seed: the DNI {taken[0]} already belongs to a patient of another owner. Two owners "
            "got the same slot: use another --owner name. Nothing was changed."
        )


def exigir_simuladores() -> None:
    """Stops if the coupons module is set to its real client (irreversible there)."""
    if get_settings().integracion_cupones == "real":
        sys.exit(
            "seed: INTEGRACION_CUPONES is real. The seed only works with the simulator of that "
            "module: the real coupons module allows one coupon per patient and group in total, "
            "so the seed would use them up. Set it to 'simulador' (or leave it unset) and run "
            "it again. Nothing was changed."
        )


def run(
    with_filler: bool = True, with_retime: bool = False, owner: str = SHARED
) -> tuple[Context, list[tuple[int, timeline.FillerStudy]]]:
    exigir_simuladores()
    ns = Namespace(owner)
    exigir_dnis_libres(ns)
    joel_patient, joel_doctor = resolver_cuentas_externas()
    # Resolved before anything is written, so a failure changes nothing.
    insurer = resolver_obra_social(ObrasSocialesReal()) if obras_sociales_reales() else None
    password_given = os.environ.get("SEED_PASSWORD", "")
    password = password_given or secrets.token_urlsafe(12)
    ctx = build_context(password, ns)
    ctx.insurer = insurer
    ctx.joel_patient, ctx.joel_doctor = joel_patient, joel_doctor
    if ctx.turnos.obtener_laboratorio(1) is None:
        sys.exit(
            "seed: there are no extraction labs. Run the block 'MIGRACIÓN N2' of "
            "supabase/schema.sql in the Supabase SQL Editor first."
        )
    create_coupons(ctx)
    joel_email = os.environ.get("SEED_JOEL_EMAIL") or f"joel.martinez@{DOMAIN}"

    for key, first, last, dni, studies in PLAN:
        email = joel_email if key == "joel" else ns.email(f"{first} {last}")
        patient = ensure_patient(ctx, key, first, last, dni, email)
        existing = seed_studies_of(ctx, patient)
        requester = requester_of(ctx, patient)
        for index, plan in enumerate(studies):
            if index < len(existing):
                continue
            plan = plan if isinstance(plan, StudyPlan) else StudyPlan(plan)
            study_id = create_study(ctx, patient, requester, genes=plan.genes)
            if requester["id"] != ctx.doctor["id"]:
                mark_as_seed(ctx, study_id)
            for stage in plan.stages:
                stage(ctx, study_id, patient)
    give_coupons(ctx)
    placed = [] if not with_filler else seed_filler(ctx)[1]
    retimed = retime(ctx, placed) if with_retime else None
    print_report(ctx, None if password_given else password, len(placed), retimed)
    return ctx, placed


def print_report(
    ctx: Context, generated_password: str | None, filler: int = 0, retimed: int | None = None
) -> None:
    rows = []
    for patient in ctx.patients.values():
        for study in seed_studies_of(ctx, patient):
            rows.append(
                (study["id"], f"{patient['first_name']} {patient['last_name']}", study["state"])
            )
    rows.sort()
    print(f"\n{'study':>6}  {'patient':<22}  state")
    print(f"{'-' * 6}  {'-' * 22}  {'-' * 30}")
    for study_id, name, state in rows:
        print(f"{study_id:>6}  {name:<22}  {state}")
    print(f"\nowner:          {ctx.ns.owner}")
    print(f"doctor:         {ctx.doctor['email']}")
    print(f"administrative: {ctx.admin['email']}")
    if ctx.joel_patient is not None:
        print(f"Joel:           the patient of {_contact(ctx.joel_patient)}")
    if ctx.joel_doctor is not None:
        print(f"Joel's doctor:  {ctx.joel_doctor['email']}")
    if generated_password:
        print(f"password of the new accounts (shown once): {generated_password}")
    else:
        print("password of the new accounts: the one in SEED_PASSWORD")
    code, discount = ctx.ns.coupon_for_joel
    print(f"coupons: {code} ({discount}%, Vigente, for Joel)")
    if filler:
        print(f"filler studies for the dashboard: {filler} (doctor {ctx.doctor['email']})")
    if retimed is not None:
        print(f"retimed studies: {retimed}")


def dry_run(
    owner: str = SHARED,
    with_reset: bool = False,
    with_filler: bool = True,
    with_retime: bool = False,
) -> None:
    """Prints what the run would create (and, with `with_reset`, what it would remove first).
    It only reads: no row, account or state is written, and no service is called."""
    exigir_simuladores()
    ns = Namespace(owner)
    print(f"seed (dry-run): owner '{owner}'")
    if not with_reset:
        exigir_dnis_libres(ns)
    joel_patient, joel_doctor = resolver_cuentas_externas()
    if with_reset:
        reset(owner, dry_run=True)
    doctor = None if with_reset else users_repository.find_by_email(ns.doctor_email)
    print("accounts:")
    for email in [*ns.account_emails(), os.environ.get("SEED_ADMIN_EMAIL") or ns.admin_email]:
        exists = not with_reset and users_repository.find_by_email(email) is not None
        print(f"  {'exists, kept' if exists else 'would create'}  {email}")
    if joel_patient is not None:
        print(f"  Joel: the patient of {os.environ['SEED_JOEL_EMAIL']} (existing, never modified)")
    if joel_doctor is not None:
        print(f"  Joel's studies are requested by {joel_doctor['email']} (existing)")
    print("coupons:")
    taken = {c.codigo for c in RepositorioCuponesSupabase().listar()} if not with_reset else set()
    for code in ns.coupons:
        print(f"  {'exists, kept' if code in taken else 'would create'}  {code}")
    print("studies:")
    total = 0
    for key, first, last, dni, studies in PLAN:
        have = 0
        if doctor is not None:
            patient = (
                joel_patient if key == "joel" and joel_patient else _patient_by_dni(ns.dni(dni))
            )
            requester = joel_doctor if key == "joel" and joel_doctor else doctor
            have = _studies_that_exist(doctor, requester, patient)
        missing = max(len(studies) - have, 0)
        total += missing
        shown = f"DNI {ns.dni(dni)}" if key != "joel" or not joel_patient else "existing patient"
        print(f"  {first} {last} ({shown}): {missing} of {len(studies)} would be created")
    if with_filler:
        filler = 0 if doctor is None else _filler_that_exist(ns, doctor, joel_doctor, joel_patient)
        filler_missing = len(timeline.FILLER_STUDIES) - filler
        total += filler_missing
        print(f"  filler: {filler_missing} of {len(timeline.FILLER_STUDIES)} would be created")
    print(f"total: {total} studies would be created, requested by {ns.doctor_email}")
    if with_retime:
        print("retime: the dates of the studies of this owner would be rewritten")
    print("seed (dry-run): nothing was written.")


def _studies_that_exist(owner_doctor: dict, requester: dict, patient: dict | None) -> int:
    """Cuántos estudios del seed tiene ese paciente con ese médico (los del médico ajeno al
    owner, solo los marcados)."""
    if patient is None:
        return 0
    rows = (
        table("studies")
        .select("id")
        .eq("patient_id", patient["id"])
        .eq("requested_by", requester["id"])
        .execute()
        .data
    )
    if requester["id"] != owner_doctor["id"]:
        marked = set(marked_study_ids([owner_doctor["id"]]))
        rows = [row for row in rows if row["id"] in marked]
    return len(rows)


def _filler_that_exist(
    ns: Namespace, doctor: dict, joel_doctor: dict | None, joel_patient: dict | None
) -> int:
    """Los estudios de relleno que ya están: los del médico de relleno (`shared`) o, para un
    owner, los de su médico menos los del recorrido."""
    if ns.shared:
        filler = users_repository.find_by_email(ns.email("relleno.medico"))
        if filler is None:
            return 0
        return len(table("studies").select("id").eq("requested_by", filler["id"]).execute().data)
    rows = table("studies").select("id").eq("requested_by", doctor["id"]).execute().data
    walkthrough = 0
    for key, _, _, dni, _ in PLAN:
        if key == "joel" and joel_doctor is not None:
            continue
        patient = joel_patient if key == "joel" and joel_patient else _patient_by_dni(ns.dni(dni))
        walkthrough += _studies_that_exist(doctor, doctor, patient)
    return max(len(rows) - walkthrough, 0)


def main() -> None:
    parser = argparse.ArgumentParser(description="Loads the demo data into Supabase.")
    parser.add_argument(
        "--owner",
        default=SHARED,
        help="whose copy of the data to load or remove (default: shared, the common one)",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="remove the rows of the owner first, then load them again",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print what would be created or removed, without writing anything",
    )
    parser.add_argument(
        "--retime",
        action="store_true",
        help="give the filler studies and the studies outside the walkthrough their dates",
    )
    parser.add_argument(
        "--without-filler", action="store_true", help="do not load the filler studies"
    )
    args = parser.parse_args()
    try:
        owner = parse_owner(args.owner)
    except ValueError as error:
        sys.exit(f"seed: {error}.")
    if supabase_admin is None:
        sys.exit("seed: SUPABASE_SERVICE_ROLE_KEY is not set.")
    if args.dry_run:
        dry_run(owner, args.reset, not args.without_filler, args.retime)
        return
    if args.reset:
        reset(owner)
    run(with_filler=not args.without_filler, with_retime=args.retime, owner=owner)


if __name__ == "__main__":
    main()
