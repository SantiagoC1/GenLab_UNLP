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

from app.modules.logistics.schemas import (
    DeliveryStatusResponse,
    DeliveryResponse,
    BatchResponse,
    BatchStudyResponse,
)

from app.modules.logistics.service import (
    get_delivery_status,
    register_delivery,
    get_batches,
    get_batch_studies,
)


CARRIER_ONLY = Depends(require_role(Rol.TRANSPORTISTA))
LAB_ADMIN_ONLY = Depends(
    require_role(Rol.ADMINISTRATIVO_LABORATORIO)
)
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

@router.get(
    "/delivery/status",
    response_model=DeliveryStatusResponse,
)
def view_delivery_status(
    date: date = Query(...),
    current_user: dict = CARRIER_ONLY,
) -> DeliveryStatusResponse:
    """Retrieve the delivery status of the authenticated carrier."""
    return get_delivery_status(
        carrier_id=str(current_user["id"]),
        route_date=date,
    )


@router.post(
    "/delivery",
    response_model=DeliveryResponse,
)
def confirm_delivery(
    date: date = Query(...),
    current_user: dict = CARRIER_ONLY,
) -> DeliveryResponse:
    """Confirm delivery and assign studies to persisted batches."""
    return register_delivery(
        carrier_id=str(current_user["id"]),
        route_date=date,
    )


@router.get(
    "/batches",
    response_model=list[BatchResponse],
)
def view_batches(
    current_user: dict = LAB_ADMIN_ONLY,
) -> list[BatchResponse]:
    """Retrieve persisted batches for laboratory administrators."""
    return get_batches()


@router.get(
    "/batches/{batch_id}/studies",
    response_model=list[BatchStudyResponse],
)
def view_batch_studies(
    batch_id: int,
    current_user: dict = LAB_ADMIN_ONLY,
) -> list[BatchStudyResponse]:
    """Retrieve the studies assigned to an existing batch."""
    return get_batch_studies(
        batch_id=batch_id,
    )

from app.modules.logistics.schemas import (
    FedexScheduleRequest,
    FedexShipmentResponse,
)
from app.modules.logistics.service import (
    get_fedex_holidays,
    schedule_fedex_pickup,
    refresh_fedex_pickup,
)


@router.get(
    "/fedex/holidays",
    response_model=list[str],
)
def view_fedex_holidays(
    current_user: dict = LAB_ADMIN_ONLY,
) -> list[str]:
    """Retrieve the configured pickup holiday calendar."""
    return get_fedex_holidays()


@router.post(
    "/batches/{batch_id}/schedule-pickup",
    response_model=FedexShipmentResponse,
    status_code=201,
)
def schedule_batch_pickup(
    request: FedexScheduleRequest,
    batch_id: int = Path(gt=0),
    current_user: dict = LAB_ADMIN_ONLY,
) -> FedexShipmentResponse:
    """Schedule a pickup for an authorized batch."""
    return schedule_fedex_pickup(
        batch_id=batch_id,
        scheduled_at=request.scheduled_at,
    )


@router.post(
    "/batches/{batch_id}/refresh-pickup",
    response_model=FedexShipmentResponse,
)
def refresh_batch_pickup(
    batch_id: int = Path(gt=0),
    current_user: dict = LAB_ADMIN_ONLY,
) -> FedexShipmentResponse:
    """Synchronize the batch with the external FedEx status."""
    return refresh_fedex_pickup(
        batch_id=batch_id,
    )

from typing import Literal

from fastapi.responses import Response

from app.modules.logistics.schemas import (
    BatchAuthorizationResponse,
)

from app.modules.logistics.service import (
    authorize_closed_batch,
    get_authorized_batch_document,
)


@router.post(
    "/batches/{batch_id}/authorize",
    response_model=BatchAuthorizationResponse,
)
def authorize_batch(
    batch_id: int = Path(gt=0),
    current_user: dict = LAB_ADMIN_ONLY,
) -> BatchAuthorizationResponse:
    """Request a simulated Ministry authorization."""
    result = authorize_closed_batch(batch_id)

    return BatchAuthorizationResponse(**result)


@router.get(
    "/batches/{batch_id}/documents/{document_type}",
)
def download_batch_document(
    document_type: Literal["csv", "permit"],
    batch_id: int = Path(gt=0),
    current_user: dict = LAB_ADMIN_ONLY,
) -> Response:
    """Download an authorized batch document."""
    content, media_type, filename = (
        get_authorized_batch_document(
            batch_id=batch_id,
            document_type=document_type,
        )
    )

    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": (
                f'attachment; filename="{filename}"'
            ),
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )