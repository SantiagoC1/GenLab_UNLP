"""Demo data for development and for the walkthrough of the oral defense (task T3).

Usage (from the repo root): `make seed`, or `make seed ARGS="--reset --retime"`.
Without Docker, from `backend/`: `python -m scripts.seed [--reset] [--retime] [--without-filler]`.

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
again with `--reset`. `--reset` only removes the rows the seed created (the studies requested by
the seed doctor and by the filler doctor, their patients, the seed coupons and the seed accounts, whose e-mail starts
with `seed.`). It never truncates a table and never touches the reused patient or anything else.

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
import os
import secrets
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from app.core.config import get_settings
from app.core.enums import EstadoEstudio as E
from app.core.enums import Rol
from app.core.errors import BusinessRuleError
from app.core.supabase_tables import table
from app.database import supabase_admin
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
JOEL_DNI = "40123456"
GENES = ["GLA", "GBA", "GAA", "IDUA", "IDS", "NPC1", "NPC2", "ARSA"]
# Coupons of the seed: the 1st is Vigente and goes to Joel, the 2nd was used by the study paid
# with Mercado Pago.
COUPON_FOR_JOEL = ("CUP-0901", 20)
COUPON_USED = ("CUP-0902", 10)
SEED_COUPONS = (COUPON_FOR_JOEL[0], COUPON_USED[0])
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


@dataclass
class Context:
    now: datetime
    password: str
    doctor: dict
    admin: dict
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


# --- accounts, patients and studies ---------------------------------------------------------


def email_of(name: str) -> str:
    """The e-mail of a seed account: `seed.` and the name without accents or spaces."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return f"{SEED_PREFIX}{plain.lower().replace(' ', '.')}@{DOMAIN}"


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
        .select("id, dni, first_name, last_name, account_user_id")
        .eq("dni", dni)
        .limit(1)
        .execute()
        .data
    )
    return rows[0] if rows else None


def seed_studies_of(ctx: Context, patient: dict, doctor: dict | None = None) -> list[dict]:
    """The studies of this patient the seed doctor (or the given one) requested, oldest first."""
    return (
        table("studies")
        .select("id, state")
        .eq("patient_id", patient["id"])
        .eq("requested_by", (doctor or ctx.doctor)["id"])
        .order("id")
        .execute()
        .data
    )


def create_study(
    ctx: Context, patient: dict, doctor: dict | None = None, gene_count: int = len(GENES)
) -> int:
    genes = [{"gene": gene, "origin": "patologia"} for gene in GENES[:gene_count]]
    row = {
        "patient_id": patient["id"],
        "requested_by": (doctor or ctx.doctor)["id"],
        "secondary_findings": False,
        "pompe_urgent": False,
    }
    return patient_repository.create_study(row, [ctx.pathology_id], genes)["id"]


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
    code, discount = COUPON_USED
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


def reach(target: E):
    """Stages from Pagado to a state of the logistics chain."""
    return [pay_privately, book, receive_sample, advance_to(target)]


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
    dni = str(timeline.FILLER_DNI_BASE + index + 1)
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
    filler_doctor = ensure_account(
        email_of("relleno.medico"), Rol.MEDICO_TRATANTE, "Relleno", "Médico", ctx.password
    )
    account = ensure_account(
        email_of("relleno.pacientes"), Rol.PACIENTE, "Relleno", "Pacientes", ctx.password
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
    existing = {c.codigo for c in ctx.coupons.listar() if c.codigo in SEED_COUPONS}
    new = [
        Cupon(code, discount, "Vigente", ctx.now)
        for code, discount in (COUPON_FOR_JOEL, COUPON_USED)
        if code not in existing
    ]
    ctx.coupons.guardar_nuevos(new)
    doctor_email = ctx.doctor["email"]
    ctx.coupons.asignar_a_medico(list(SEED_COUPONS), doctor_email)


def give_coupons(ctx: Context) -> None:
    ctx.coupons.asignar_a_paciente(COUPON_FOR_JOEL[0], _contact(ctx.patients["joel"]))
    ctx.coupons.asignar_a_paciente(COUPON_USED[0], _contact(ctx.patients["martin"]))


def _contact(patient: dict) -> str:
    return users_repository.find_by_id(patient["account_user_id"])["email"]


# --- reset: only the rows of the seed -----------------------------------------------------


def reset() -> None:
    exigir_simuladores()
    for doctor_email in (email_of("medico"), email_of("relleno.medico")):
        _remove_studies_of(doctor_email)
    # A payment that is not part of the seed (a manual test) may reference a seed coupon: it is
    # kept, with its `coupon_code`, and only the link to the coupon is removed.
    coupon_ids = [
        c["id"]
        for c in table("coupons").select("id").in_("code", list(SEED_COUPONS)).execute().data
    ]
    if coupon_ids:
        table("payments").update({"coupon_id": None}).in_("coupon_id", coupon_ids).execute()
    table("coupons").delete().in_("code", list(SEED_COUPONS)).execute()
    for user in users_repository.list_users():
        if user["email"].startswith(SEED_PREFIX) and user["email"].endswith(f"@{DOMAIN}"):
            supabase_admin.auth.admin.delete_user(user["id"])
    print("seed: the rows of the seed were removed.")


def _remove_studies_of(doctor_email: str) -> None:
    """The studies a seed doctor requested, with what hangs from them, and their patients."""
    doctor = users_repository.find_by_email(doctor_email)
    if doctor is not None:
        studies = table("studies").select("id").eq("requested_by", doctor["id"]).execute().data
        ids = [s["id"] for s in studies]
        if ids:
            for name in STUDY_DEPENDENTS:
                table(name).delete().in_("study_id", ids).execute()
            table("studies").delete().in_("id", ids).execute()
        patients = table("patients").select("id").eq("registered_by", doctor["id"]).execute().data
        if patients:
            patient_ids = [p["id"] for p in patients]
            table("coupons").update({"patient_id": None}).in_("patient_id", patient_ids).execute()
            table("patients").delete().in_("id", patient_ids).execute()


# --- main ---------------------------------------------------------------------------------


def build_context(password: str) -> Context:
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
    doctor = ensure_account(email_of("medico"), Rol.MEDICO_TRATANTE, "Ana", "Pérez", password)
    admin = ensure_account(
        os.environ.get("SEED_ADMIN_EMAIL") or email_of("administrativo"),
        Rol.ADMINISTRATIVO_LABORATORIO,
        "Marta",
        "Díaz",
        password,
    )
    ctx = Context(
        now=now,
        password=password,
        doctor=doctor,
        admin=admin,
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
    )
    return ctx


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
    with_filler: bool = True, with_retime: bool = False
) -> tuple[Context, list[tuple[int, timeline.FillerStudy]]]:
    exigir_simuladores()
    # Resolved before anything is written, so a failure changes nothing.
    insurer = resolver_obra_social(ObrasSocialesReal()) if obras_sociales_reales() else None
    password_given = os.environ.get("SEED_PASSWORD", "")
    password = password_given or secrets.token_urlsafe(12)
    ctx = build_context(password)
    ctx.insurer = insurer
    if ctx.turnos.obtener_laboratorio(1) is None:
        sys.exit(
            "seed: there are no extraction labs. Run the block 'MIGRACIÓN N2' of "
            "supabase/schema.sql in the Supabase SQL Editor first."
        )
    create_coupons(ctx)
    joel_email = os.environ.get("SEED_JOEL_EMAIL", f"joel.martinez@{DOMAIN}")

    for key, first, last, dni, studies in PLAN:
        email = joel_email if key == "joel" else email_of(f"{first} {last}")
        patient = ensure_patient(ctx, key, first, last, dni, email)
        existing = seed_studies_of(ctx, patient)
        for index, stages in enumerate(studies):
            if index < len(existing):
                continue
            study_id = create_study(ctx, patient)
            for stage in stages:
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
    print(f"\ndoctor:         {ctx.doctor['email']}")
    print(f"administrative: {ctx.admin['email']}")
    if generated_password:
        print(f"password of the new accounts (shown once): {generated_password}")
    else:
        print("password of the new accounts: the one in SEED_PASSWORD")
    print(f"coupons: {COUPON_FOR_JOEL[0]} ({COUPON_FOR_JOEL[1]}%, Vigente, for Joel)")
    if filler:
        print(f"filler studies for the dashboard: {filler} (doctor {email_of('relleno.medico')})")
    if retimed is not None:
        print(f"retimed studies: {retimed}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Loads the demo data into Supabase.")
    parser.add_argument(
        "--reset", action="store_true", help="remove the seed rows first, then load them again"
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
    if supabase_admin is None:
        sys.exit("seed: SUPABASE_SERVICE_ROLE_KEY is not set.")
    if args.reset:
        reset()
    run(with_filler=not args.without_filler, with_retime=args.retime)


if __name__ == "__main__":
    main()
