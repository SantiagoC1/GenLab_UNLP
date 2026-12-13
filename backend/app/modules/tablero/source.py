"""What the management dashboard reads: a read-only snapshot of the studies and the money.

The service computes every indicator from a `Snapshot`, so the same code serves the database
(`source_supabase.py`) and the in-memory repositories of `DEV_AUTH=true` (`source_memory.py`).
Nothing here writes.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime

from app.core import dev_auth

# `payments.method` of the entries recorded when an obra social authorizes a study:
# "obra_social (OSDE)". They are invoiced to the obra social, not cash received.
INSURER_METHOD_PREFIX = "obra_social ("


def insurer_of(method: str) -> str | None:
    """The obra social of an `obra_social (name)` method, or None for any other method."""
    if method.startswith(INSURER_METHOD_PREFIX) and method.endswith(")"):
        return method[len(INSURER_METHOD_PREFIX) : -1]
    return None


@dataclass(frozen=True)
class StudyRow:
    id: int
    patient: str
    state: str
    created_at: datetime | None
    state_changed_at: datetime | None


@dataclass(frozen=True)
class Transition:
    study_id: int
    from_state: str | None
    to_state: str
    at: datetime


@dataclass(frozen=True)
class BudgetRow:
    study_id: int
    amount_usd: int
    issued_at: datetime | None
    coupon_pct: int | None = None


@dataclass(frozen=True)
class PaymentRow:
    study_id: int
    amount_usd: int
    method: str
    paid_at: datetime
    coupon_code: str | None = None


@dataclass(frozen=True)
class AuthorizationRow:
    study_id: int
    insurer: str
    status: str
    chosen_at: datetime | None


@dataclass
class Snapshot:
    studies: list[StudyRow] = field(default_factory=list)
    transitions: list[Transition] = field(default_factory=list)
    budgets: list[BudgetRow] = field(default_factory=list)
    payments: list[PaymentRow] = field(default_factory=list)
    authorizations: list[AuthorizationRow] = field(default_factory=list)


class DashboardSource(ABC):
    @abstractmethod
    def load(self) -> Snapshot: ...


def get_source() -> DashboardSource:
    if dev_auth.is_enabled():
        from app.modules.tablero.source_memory import MemorySource

        return MemorySource()
    from app.modules.tablero.source_supabase import SupabaseSource

    return SupabaseSource()
