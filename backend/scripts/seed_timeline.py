"""The dated part of the demo data: the filler studies of the management dashboard and the dates
`--retime` gives to the studies of the seed.

Pure data and date arithmetic, nothing here touches the database. Everything is deterministic: the
same plan on the same day gives the same dates, so running `--retime` twice changes nothing.

Why filler studies: with only the walkthrough studies, every date of the seed is "now" and the
dashboard would be flat. The filler studies spread over about five months and are built so that
they never show up in the trays of the demo users (see `FILLER_KINDS`).
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from app.modules.turnos.reglas import ARG

# Calendar days between the changes of a study that goes the whole way. A study that stops
# earlier uses the first ones. Extra changes (a resampling) use `EXTRA_GAP_DAYS`.
STANDARD_GAPS = (2, 4, 5, 2, 1, 7, 20, 3, 9)
EXTRA_GAP_DAYS = 3
# The first changes wait a few days more or less, by `variation`, so the months do not look alike.
VARIED_GAPS = (0, 1, 2, 5)
# The budget is issued the same day the study is created, a few hours later.
BUDGET_DELAY = timedelta(hours=3)

# Kinds of filler study and where they end. None of them ends in a state that a demo user's tray
# lists for every study: not En viaje a Corea or En el área de bioinformática (the resampling
# list), no coverage waiting for its answer (the authorization tray), none without a budget (the
# tray of the budgets) and no appointment at all (no slot of the walkthrough is taken).
DONE_PRIVATE = "done_private"
DONE_INSURER = "done_insurer"
DONE_MERCADOPAGO = "done_mercadopago"
WAITING_PAYMENT = "waiting_payment"  # Creado, with budget, not paid
PAID_WAITING = "paid_waiting"  # Pagado
INSURER_WAITING = "insurer_waiting"  # Autorizado
REJECTED = "rejected"  # Rechazado, without a court decision
FILLER_KINDS = (
    DONE_PRIVATE,
    DONE_INSURER,
    DONE_MERCADOPAGO,
    WAITING_PAYMENT,
    PAID_WAITING,
    INSURER_WAITING,
    REJECTED,
)


@dataclass(frozen=True)
class FillerStudy:
    kind: str
    patient: int  # index in `FILLER_PATIENTS`
    end_days_ago: int  # the last change of the study, in days before today
    variation: int  # 0, 1 or 2
    genes: int  # how many genes: 3 to 5 cost USD 500, then USD 30 more each


FILLER_PATIENTS = (
    ("Valentina", "Acosta"),
    ("Mateo", "Benítez"),
    ("Camila", "Cabrera"),
    ("Santiago", "Domínguez"),
    ("Julieta", "Escobar"),
    ("Lucas", "Figueroa"),
    ("Martina", "Giménez"),
    ("Tomás", "Herrera"),
    ("Agustina", "Ibáñez"),
    ("Nicolás", "Juárez"),
    ("Brenda", "Koch"),
    ("Federico", "Luna"),
)
FILLER_DNI_BASE = 91000000
FILLER_INSURERS = (("OSDE", 80), ("Swiss Medical", 70), ("Galeno", 75), ("Medifé", 60))
# Coupons the filler payments say they used: they are only a code and a percentage on the payment,
# no coupon of the module is created or spent.
FILLER_COUPONS = (("DEMO-10", 10), ("DEMO-15", 15), ("DEMO-20", 20))


def _plan() -> tuple[FillerStudy, ...]:
    studies = []
    done_kinds = [DONE_PRIVATE] * 8 + [DONE_INSURER] * 6 + [DONE_MERCADOPAGO] * 4
    # Eighteen studies with their result, from three days to five months ago.
    for k, kind in enumerate(done_kinds):
        studies.append(FillerStudy(kind, (k * 5 + 1) % 12, 3 + 9 * k, k % 3, 3 + k % 6))
    waiting = (
        (WAITING_PAYMENT, 0, 3),
        (WAITING_PAYMENT, 3, 6),
        (WAITING_PAYMENT, 5, 11),
        (WAITING_PAYMENT, 3, 19),
        (WAITING_PAYMENT, 8, 38),
        (PAID_WAITING, 1, 4),
        (PAID_WAITING, 6, 9),
        (PAID_WAITING, 10, 22),
        (INSURER_WAITING, 2, 6),
        (INSURER_WAITING, 7, 16),
        (REJECTED, 4, 5),
        (REJECTED, 9, 27),
    )
    for k, (kind, patient, end) in enumerate(waiting):
        studies.append(FillerStudy(kind, patient, end, k % 3, 4 + k % 5))
    return tuple(studies)


FILLER_STUDIES = _plan()

# The studies of the seed that are not part of the live walkthrough get their dates too:
# (patient key, order of the study) -> days before today of its last change. The four patients of
# the walkthrough (Joel, Lucía, Sofía and Martín) are never retimed: their dates are the real ones.
RETIMED_DEMO_STUDIES = {
    ("paula", 0): 12,
    ("paula", 1): 8,
    ("diego", 0): 3,
    ("diego", 1): 6,
    ("carla", 0): 20,
    ("carla", 1): 9,
    ("hernan", 0): 4,
    ("hernan", 1): 8,
}
RETIMED_DEMO_VARIATION = 1


def today_in_argentina(now: datetime) -> date:
    return now.astimezone(ARG).date()


def moments(
    changes: int, end_days_ago: int, today: date, variation: int, sequence: int
) -> list[datetime]:
    """The date of each of the `changes` of a study, oldest first, ending `end_days_ago` days ago.

    Always at least a day apart and never later than yesterday. The hour and the minute depend on
    `sequence` (the place of the study in the plan) so they do not all say 09:00.
    """
    gaps = [
        (STANDARD_GAPS[i] if i < len(STANDARD_GAPS) else EXTRA_GAP_DAYS)
        + (variation if i in VARIED_GAPS else 0)
        for i in range(changes - 1)
    ]
    result = []
    for i in range(changes):
        days_ago = max(end_days_ago, 1) + sum(gaps[i:])
        hour = 9 + (sequence * 5 + i * 3) % 8
        minute = (sequence * 7 + i * 13) % 60
        day = today - timedelta(days=days_ago)
        result.append(datetime.combine(day, time(hour, minute), tzinfo=ARG))
    return result
