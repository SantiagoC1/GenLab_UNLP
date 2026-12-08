"""The indicators of the management dashboard, computed from a `Snapshot`.

Calendar time throughout (weekends and holidays count). Months are the months of Argentina
(UTC-3). Every amount is in USD; the only ARS figure is a labelled reference. Current-state
indicators (studies stuck now, payment delays, balances) look at today and ignore the date range.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from app.core.enums import EstadoEstudio
from app.core.errors import BusinessRuleError
from app.modules.presupuesto_pago.importes import convertir_a_ars, usd_rate
from app.modules.presupuesto_pago.paciente import importe_con_descuento
from app.modules.tablero import schemas
from app.modules.tablero.source import Snapshot, insurer_of

ART = timezone(timedelta(hours=-3), "ART")
FINAL_STATE = EstadoEstudio.RESULTADO_DISPONIBLE.value
STATE_ORDER = {state.value: index for index, state in enumerate(EstadoEstudio)}
AGE_BUCKETS = (("0 a 3 días", 0, 3), ("4 a 7 días", 4, 7), ("8 a 14 días", 8, 14))
LAST_BUCKET = "Más de 14 días"
SLOWEST_LIMIT = 5
CALENDAR_NOTE = "Tiempo corrido de calendario: cuentan fines de semana y feriados."
INSURER_NOTE = (
    "Facturado a obra social es lo que se registró al autorizar cada estudio. "
    "No se sabe si la obra social pagó: no es dinero cobrado."
)


@dataclass(frozen=True)
class DateRange:
    since: date | None = None
    until: date | None = None

    def __post_init__(self) -> None:
        if self.since and self.until and self.since > self.until:
            raise BusinessRuleError(
                "La fecha desde no puede ser posterior a la fecha hasta.",
                status_code=422,
                code="rango_invalido",
            )

    def contains(self, moment: datetime) -> bool:
        local = moment.astimezone(ART).date()
        return (self.since is None or local >= self.since) and (
            self.until is None or local <= self.until
        )


def month_of(moment: datetime) -> str:
    return moment.astimezone(ART).strftime("%Y-%m")


def _mean(values: list[float]) -> int:
    return round(sum(values) / len(values))


def _stays(snapshot: Snapshot, period: DateRange) -> list[tuple[str, datetime, float]]:
    """Finished stays `(state, start, seconds)` that started inside the range.

    A stay lasts from the change that entered the state to the next change of the study. The one
    still open (and the final state) has no duration yet and is left out.
    """
    by_study: dict[int, list] = defaultdict(list)
    for transition in snapshot.transitions:
        by_study[transition.study_id].append(transition)
    stays = []
    for changes in by_study.values():
        changes.sort(key=lambda c: c.at)
        for current, following in zip(changes, changes[1:], strict=False):
            if period.contains(current.at):
                seconds = (following.at - current.at).total_seconds()
                stays.append((current.to_state, current.at, seconds))
    return stays


def _state_times(stays: list[tuple[str, datetime, float]]) -> list[schemas.StateTime]:
    grouped: dict[str, list[float]] = defaultdict(list)
    for state, _start, seconds in stays:
        grouped[state].append(seconds)
    return [
        schemas.StateTime(state=state, mean_seconds=_mean(values), stays=len(values))
        for state, values in sorted(grouped.items(), key=lambda item: STATE_ORDER[item[0]])
    ]


def times(snapshot: Snapshot, period: DateRange) -> schemas.TimesOut:
    stays = _stays(snapshot, period)
    by_month: dict[str, list] = defaultdict(list)
    for stay in stays:
        by_month[month_of(stay[1])].append(stay)

    created = {s.id: s.created_at for s in snapshot.studies}
    result_month: dict[str, list[float]] = defaultdict(list)
    for transition in snapshot.transitions:
        started = created.get(transition.study_id)
        if transition.to_state == FINAL_STATE and started and period.contains(transition.at):
            result_month[month_of(transition.at)].append((transition.at - started).total_seconds())
    every = [seconds for values in result_month.values() for seconds in values]

    return schemas.TimesOut(
        by_state=_state_times(stays),
        monthly_by_state=[
            schemas.MonthStateTimes(month=month, states=_state_times(by_month[month]))
            for month in sorted(by_month)
        ],
        request_to_result_monthly=[
            schemas.MonthTotalTime(
                month=month,
                mean_seconds=_mean(result_month[month]),
                studies=len(result_month[month]),
            )
            for month in sorted(result_month)
        ],
        request_to_result=schemas.TotalTime(
            mean_seconds=_mean(every) if every else None, studies=len(every)
        ),
        notes=[
            CALENDAR_NOTE,
            "Cada permanencia se cuenta en el mes en que empezó. "
            "Solo entran las permanencias ya terminadas.",
            "De la solicitud al resultado: estudios con resultado disponible en el período.",
        ],
    )


def _bucket_label(days: int) -> str:
    for label, low, high in AGE_BUCKETS:
        if low <= days <= high:
            return label
    return LAST_BUCKET


def bottlenecks(snapshot: Snapshot, period: DateRange, now: datetime) -> schemas.BottlenecksOut:
    ages: dict[str, list[int]] = defaultdict(list)
    without_date = 0
    for study in snapshot.studies:
        if study.state == FINAL_STATE:
            continue
        if study.state_changed_at is None:
            without_date += 1
            continue
        ages[study.state].append(max(0, (now - study.state_changed_at).days))

    labels = [label for label, _low, _high in AGE_BUCKETS] + [LAST_BUCKET]
    stuck = []
    for state, days in sorted(ages.items(), key=lambda item: STATE_ORDER[item[0]]):
        counts = defaultdict(int)
        for age in days:
            counts[_bucket_label(age)] += 1
        stuck.append(
            schemas.StuckState(
                state=state,
                total=len(days),
                buckets=[schemas.AgeBucket(label=label, count=counts[label]) for label in labels],
                oldest_days=max(days),
            )
        )
    slowest = sorted(_state_times(_stays(snapshot, period)), key=lambda t: -t.mean_seconds)
    return schemas.BottlenecksOut(
        stuck_now=stuck,
        without_date=without_date,
        slowest_states=slowest[:SLOWEST_LIMIT],
        notes=[
            CALENDAR_NOTE,
            "Los estudios detenidos son los de hoy y no dependen del rango de fechas. "
            "La antigüedad es el tiempo desde el último cambio de estado.",
            "Los estados más lentos usan el rango: tiempo medio de las permanencias terminadas.",
        ],
    )


def _invoiced(snapshot: Snapshot, period: DateRange) -> list[schemas.InsurerInvoiced]:
    totals: dict[str, list[int]] = defaultdict(list)
    for payment in snapshot.payments:
        insurer = insurer_of(payment.method)
        if insurer is not None and period.contains(payment.paid_at):
            totals[insurer].append(payment.amount_usd)
    return [
        schemas.InsurerInvoiced(insurer=name, invoiced_usd=sum(values), studies=len(values))
        for name, values in sorted(totals.items(), key=lambda item: (-sum(item[1]), item[0]))
    ]


def cash(snapshot: Snapshot, period: DateRange) -> schemas.CashOut:
    budget_of = {b.study_id: b.amount_usd for b in snapshot.budgets}
    months: dict[str, list[tuple[int, int]]] = defaultdict(list)
    for payment in snapshot.payments:
        if insurer_of(payment.method) is not None or not period.contains(payment.paid_at):
            continue
        discount = 0
        if payment.coupon_code and payment.study_id in budget_of:
            discount = max(0, budget_of[payment.study_id] - payment.amount_usd)
        months[month_of(payment.paid_at)].append((payment.amount_usd, discount))

    monthly = [
        schemas.MonthCash(
            month=month,
            collected_usd=sum(a for a, _d in rows),
            discount_usd=sum(d for _a, d in rows),
            payments=len(rows),
        )
        for month, rows in sorted(months.items())
    ]
    collected = sum(m.collected_usd for m in monthly)
    reference = None
    if monthly:
        rate = usd_rate()
        reference = schemas.ArsReference(
            amount_ars=float(convertir_a_ars(collected, rate)),
            usd_rate=float(rate),
            label="Referencia al tipo de cambio configurado hoy. No se suma a los USD.",
        )
    return schemas.CashOut(
        monthly=monthly,
        collected_usd=collected,
        discount_usd=sum(m.discount_usd for m in monthly),
        reference_ars=reference,
        invoiced_to_insurers=_invoiced(snapshot, period),
        notes=[
            "Importes en USD. Cobrado: pagos particulares y de Mercado Pago, ya con el cupón aplicado.",
            "Descuento de cupones: presupuesto menos lo cobrado, en los pagos con cupón.",
            INSURER_NOTE,
        ],
    )


def _unpaid(snapshot: Snapshot, now: datetime) -> list[tuple[str, int, int, int]]:
    """Studies waiting for the patient to pay: `(patient, study_id, balance_usd, days)`.

    A study in Creado with a budget, no payment and no coverage request in the way. The balance is
    the budget with the coupon the patient applied.
    """
    paid = {p.study_id for p in snapshot.payments}
    waiting_insurer = {a.study_id for a in snapshot.authorizations if a.status == "Pendiente"}
    budgets = {b.study_id: b for b in snapshot.budgets}
    rows = []
    for study in snapshot.studies:
        budget = budgets.get(study.id)
        if (
            study.state != EstadoEstudio.CREADO.value
            or budget is None
            or budget.issued_at is None
            or study.id in paid
            or study.id in waiting_insurer
        ):
            continue
        balance = (
            budget.amount_usd
            if budget.coupon_pct is None
            else importe_con_descuento(budget.amount_usd, budget.coupon_pct)
        )
        rows.append((study.patient, study.id, balance, max(0, (now - budget.issued_at).days)))
    return rows


def payment_delays(
    snapshot: Snapshot, now: datetime, threshold_days: int
) -> schemas.PaymentDelaysOut:
    overdue = sorted(
        (
            schemas.OverdueStudy(
                study_id=study_id, patient=patient, balance_usd=balance, days_waiting=days
            )
            for patient, study_id, balance, days in _unpaid(snapshot, now)
            if days >= threshold_days
        ),
        key=lambda o: (-o.days_waiting, o.study_id),
    )
    names = {s.id: s.patient for s in snapshot.studies}
    study_state = {s.id: s.state for s in snapshot.studies}
    pending = sorted(
        (
            schemas.PendingAuthorization(
                study_id=a.study_id,
                patient=names.get(a.study_id, ""),
                insurer=a.insurer,
                days_waiting=None if a.chosen_at is None else max(0, (now - a.chosen_at).days),
            )
            for a in snapshot.authorizations
            if a.status == "Pendiente" and study_state.get(a.study_id) == "Creado"
        ),
        key=lambda p: (-(p.days_waiting or 0), p.study_id),
    )
    return schemas.PaymentDelaysOut(
        threshold_days=threshold_days,
        overdue=overdue,
        overdue_balance_usd=sum(o.balance_usd for o in overdue),
        pending_authorizations=pending,
        notes=[
            CALENDAR_NOTE,
            f"Sin pagar: estudios en Creado con presupuesto emitido hace {threshold_days} días o más, "
            "sin pago y sin una autorización de obra social en trámite.",
            "Importes en USD, con el cupón que el paciente aplicó.",
        ],
    )


def debts(snapshot: Snapshot, period: DateRange, now: datetime) -> schemas.DebtsOut:
    grouped: dict[str, list[tuple[int, int]]] = defaultdict(list)
    for patient, _study_id, balance, days in _unpaid(snapshot, now):
        grouped[patient].append((balance, days))
    by_patient = sorted(
        (
            schemas.PatientDebt(
                patient=patient,
                studies=len(rows),
                balance_usd=sum(b for b, _d in rows),
                oldest_days=max(d for _b, d in rows),
            )
            for patient, rows in grouped.items()
        ),
        key=lambda d: (-d.balance_usd, d.patient),
    )
    return schemas.DebtsOut(
        by_patient=by_patient,
        total_balance_usd=sum(d.balance_usd for d in by_patient),
        invoiced_to_insurers=_invoiced(snapshot, period),
        notes=[
            "Saldo por paciente: estudios con presupuesto emitido y sin pagar, en USD. "
            "Es un saldo a cobrar, no una deuda con vencimiento. Los pacientes se agrupan por nombre.",
            INSURER_NOTE,
            "El facturado a obra social usa el rango de fechas; el saldo por paciente es el de hoy.",
        ],
    )
