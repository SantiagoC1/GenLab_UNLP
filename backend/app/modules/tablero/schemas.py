from pydantic import BaseModel

from app.core.enums import EstadoEstudio


class StateTime(BaseModel):
    state: EstadoEstudio
    mean_seconds: int
    stays: int


class MonthStateTimes(BaseModel):
    month: str  # YYYY-MM
    states: list[StateTime]


class MonthTotalTime(BaseModel):
    month: str  # the month the result became available
    mean_seconds: int
    studies: int


class TotalTime(BaseModel):
    mean_seconds: int | None
    studies: int


class TimesOut(BaseModel):
    by_state: list[StateTime]
    monthly_by_state: list[MonthStateTimes]
    request_to_result_monthly: list[MonthTotalTime]
    request_to_result: TotalTime
    notes: list[str]


class AgeBucket(BaseModel):
    label: str
    count: int


class StuckState(BaseModel):
    state: EstadoEstudio
    total: int
    buckets: list[AgeBucket]
    oldest_days: int


class BottlenecksOut(BaseModel):
    stuck_now: list[StuckState]
    without_date: int
    slowest_states: list[StateTime]
    notes: list[str]


class MonthCash(BaseModel):
    month: str
    collected_usd: int
    discount_usd: int
    payments: int


class InsurerInvoiced(BaseModel):
    insurer: str
    invoiced_usd: int
    studies: int


class ArsReference(BaseModel):
    amount_ars: float
    usd_rate: float
    label: str


class CashOut(BaseModel):
    monthly: list[MonthCash]
    collected_usd: int
    discount_usd: int
    reference_ars: ArsReference | None
    invoiced_to_insurers: list[InsurerInvoiced]
    notes: list[str]


class OverdueStudy(BaseModel):
    study_id: int
    patient: str
    balance_usd: int
    days_waiting: int


class PendingAuthorization(BaseModel):
    study_id: int
    patient: str
    insurer: str
    days_waiting: int | None


class PaymentDelaysOut(BaseModel):
    threshold_days: int
    overdue: list[OverdueStudy]
    overdue_balance_usd: int
    pending_authorizations: list[PendingAuthorization]
    notes: list[str]


class PatientDebt(BaseModel):
    patient: str
    studies: int
    balance_usd: int
    oldest_days: int


class DebtsOut(BaseModel):
    by_patient: list[PatientDebt]
    total_balance_usd: int
    invoiced_to_insurers: list[InsurerInvoiced]
    notes: list[str]
