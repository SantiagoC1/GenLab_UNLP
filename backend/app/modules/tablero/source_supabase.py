"""The dashboard source over Supabase: only reads, always paginated.

PostgREST answers at most 1000 rows per request, so every table is read page by page until a page
comes back short. Explicit columns everywhere, in a stable order so the pages do not overlap.
"""

from datetime import datetime

from app.core.supabase_tables import table
from app.modules.tablero.source import (
    AuthorizationRow,
    BudgetRow,
    DashboardSource,
    PaymentRow,
    Snapshot,
    StudyRow,
    Transition,
)

PAGE_SIZE = 1000

STUDY_COLUMNS = "id, patient_id, state, created_at, state_changed_at"
PATIENT_COLUMNS = "id, first_name, last_name"
HISTORY_COLUMNS = "id, study_id, from_state, to_state, changed_at"
BUDGET_COLUMNS = "study_id, amount_usd, issued_at, applied_coupon_pct"
PAYMENT_COLUMNS = "id, study_id, amount_usd, method, coupon_code, paid_at"
AUTHORIZATION_COLUMNS = "id, study_id, insurance_name, status, chosen_at"


def fetch_all(name: str, columns: str, order: str = "id") -> list[dict]:
    """Every row of a table, page by page."""
    rows: list[dict] = []
    start = 0
    while True:
        page = (
            table(name)
            .select(columns)
            .order(order)
            .range(start, start + PAGE_SIZE - 1)
            .execute()
            .data
        )
        rows.extend(page)
        if len(page) < PAGE_SIZE:
            return rows
        start += PAGE_SIZE


def _when(value: str | None) -> datetime | None:
    return None if value is None else datetime.fromisoformat(value)


def _usd(value) -> int:
    """`numeric(10, 2)` comes back as a number: the amounts are whole dollars."""
    return int(round(float(value)))


class SupabaseSource(DashboardSource):
    def load(self) -> Snapshot:
        patients = {
            p["id"]: f"{p['first_name']} {p['last_name']}"
            for p in fetch_all("patients", PATIENT_COLUMNS)
        }
        return Snapshot(
            studies=[
                StudyRow(
                    s["id"],
                    patients.get(s["patient_id"], ""),
                    s["state"],
                    _when(s["created_at"]),
                    _when(s["state_changed_at"]),
                )
                for s in fetch_all("studies", STUDY_COLUMNS)
            ],
            transitions=[
                Transition(h["study_id"], h["from_state"], h["to_state"], _when(h["changed_at"]))
                for h in fetch_all("study_state_history", HISTORY_COLUMNS)
            ],
            budgets=[
                BudgetRow(
                    b["study_id"],
                    _usd(b["amount_usd"]),
                    _when(b["issued_at"]),
                    b["applied_coupon_pct"],
                )
                for b in fetch_all("budgets", BUDGET_COLUMNS, order="study_id")
            ],
            payments=[
                PaymentRow(
                    p["study_id"],
                    _usd(p["amount_usd"]),
                    p["method"],
                    _when(p["paid_at"]),
                    p["coupon_code"],
                )
                for p in fetch_all("payments", PAYMENT_COLUMNS)
            ],
            authorizations=[
                AuthorizationRow(
                    a["study_id"], a["insurance_name"], a["status"], _when(a["chosen_at"])
                )
                for a in fetch_all("authorizations", AUTHORIZATION_COLUMNS)
            ],
        )
