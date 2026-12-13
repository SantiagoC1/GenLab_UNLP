from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel


class Filters(BaseModel):
    since: date | None = None
    until: date | None = None
    doctor_id: UUID | None = None
    pathology_id: int | None = None


class Option(BaseModel):
    id: str
    name: str


class FiltersOut(BaseModel):
    doctors: list[Option]
    pathologies: list[Option]


class LoadOut(BaseModel):
    loaded_at: datetime | None
    studies: int | None


class Metrics(BaseModel):
    studies: int
    budget_usd: float
    collected_usd: float
    coupon_discount_usd: float
    avg_days_to_result: float | None
    rejection_rate: float | None
    resampling_rate: float | None
    pompe_urgent: int
    avg_genes: float | None


class Group(Metrics):
    key: str
    label: str


class GroupedOut(BaseModel):
    group_by: str
    groups: list[Group]


class StudyDetail(BaseModel):
    study_id: int
    request_date: date
    patient: str
    doctor: str
    pathologies: list[str]
    insurer: str
    state: str
    budget_usd: float
    collected_usd: float
    days_request_to_result: float | None


class DetailOut(BaseModel):
    total: int
    items: list[StudyDetail]
