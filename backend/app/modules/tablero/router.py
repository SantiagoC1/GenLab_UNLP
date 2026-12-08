"""Management dashboard (read only): times, bottlenecks, cash, payment delays and debts."""

from datetime import UTC, date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.enums import Rol
from app.core.security import require_role
from app.modules.tablero import service
from app.modules.tablero.schemas import (
    BottlenecksOut,
    CashOut,
    DebtsOut,
    PaymentDelaysOut,
    TimesOut,
)
from app.modules.tablero.service import DateRange
from app.modules.tablero.source import DashboardSource, Snapshot, get_source

DEFAULT_DELAY_DAYS = 7
MAX_DELAY_DAYS = 3650

router = APIRouter(
    prefix="/tablero",
    tags=["tablero"],
    dependencies=[Depends(require_role(Rol.GERENTE_MEDICO, Rol.ADMINISTRADOR_GENERAL))],
)


def get_clock() -> datetime:
    """Now. A dependency so the tests can fix it."""
    return datetime.now(UTC)


def get_snapshot(source: Annotated[DashboardSource, Depends(get_source)]) -> Snapshot:
    return source.load()


Data = Annotated[Snapshot, Depends(get_snapshot)]
Now = Annotated[datetime, Depends(get_clock)]


def get_period(
    since: Annotated[date | None, Query(alias="desde")] = None,
    until: Annotated[date | None, Query(alias="hasta")] = None,
) -> DateRange:
    return DateRange(since, until)


Period = Annotated[DateRange, Depends(get_period)]


@router.get("/tiempos")
def times(data: Data, period: Period) -> TimesOut:
    """Mean time per state and from request to result, by month."""
    return service.times(data, period)


@router.get("/cuellos-de-botella")
def bottlenecks(data: Data, period: Period, now: Now) -> BottlenecksOut:
    """Studies stuck today by state and age, and the slowest states."""
    return service.bottlenecks(data, period, now)


@router.get("/caja")
def cash(data: Data, period: Period) -> CashOut:
    """Money collected by month with the coupon discounts, apart from what is invoiced to obras sociales."""
    return service.cash(data, period)


@router.get("/retrasos-de-pago")
def payment_delays(
    data: Data,
    now: Now,
    days: Annotated[int, Query(alias="dias", ge=0, le=MAX_DELAY_DAYS)] = DEFAULT_DELAY_DAYS,
) -> PaymentDelaysOut:
    """Studies with the budget issued and not paid for `dias` days or more."""
    return service.payment_delays(data, now, days)


@router.get("/deudas")
def debts(data: Data, period: Period, now: Now) -> DebtsOut:
    """Balance to collect by patient, and what was invoiced to each obra social."""
    return service.debts(data, period, now)
