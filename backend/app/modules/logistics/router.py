from datetime import date

from fastapi import APIRouter, Depends, Path, Query

from app.core.enums import Rol
from app.core.security import require_role
from app.modules.logistics.schemas import (
    DailyRouteResponse,
    PickupResponse,
)
from app.modules.logistics.service import (
    get_daily_route,
    register_pickup,
)


CARRIER_ONLY = Depends(require_role(Rol.TRANSPORTISTA))
router = APIRouter(prefix="/logistics", tags=["logistics"])


@router.get("/ping")
def ping() -> dict[str, str]:
    return {"modulo": "logistics"}


@router.get(
    "/daily-route",
    response_model=DailyRouteResponse,
)
def view_daily_route(
    date: date = Query(default_factory=date.today),
    current_user: dict = CARRIER_ONLY,
) -> DailyRouteResponse:
    """Retrieve the daily route assigned to the authenticated carrier."""

    return get_daily_route(str(current_user["id"]), date)


@router.post(
    "/daily-route/stops/{laboratory_id}/pickup",
    response_model=PickupResponse,
    status_code=200,
)
def confirm_pickup(
    laboratory_id: int = Path(gt=0),
    date: date = Query(...),
    current_user: dict = CARRIER_ONLY,
) -> PickupResponse:
    """Confirm sample pickup at an assigned collection stop."""

    return register_pickup(
        carrier_id=str(current_user["id"]),
        route_date=date,
        laboratory_id=laboratory_id,
    )