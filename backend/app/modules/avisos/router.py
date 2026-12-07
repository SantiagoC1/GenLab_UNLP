from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query

from app.core.security import get_current_user

from app.modules.avisos.schemas import (
    NotificationResponse,
    PendingNotificationsResponse,
)

from app.modules.avisos.servicio import (
    ServicioAvisos,
    obtener_servicio,
)


router = APIRouter(
    prefix="/avisos",
    tags=["avisos"],
)


CurrentUser = Annotated[
    dict,
    Depends(get_current_user),
]

NotificationService = Annotated[
    ServicioAvisos,
    Depends(obtener_servicio),
]


@router.get("/ping")
def ping() -> dict[str, str]:
    """Check whether the notifications module is available."""
    return {"modulo": "avisos"}


@router.get(
    "",
    response_model=list[NotificationResponse],
)
def list_notifications(
    user: CurrentUser,
    service: NotificationService,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[NotificationResponse]:
    """Return the current user's notifications."""

    notifications = service.listar_notificaciones(
        usuario_id=user["id"],
        limite=limit,
        desplazamiento=offset,
    )

    return [
        NotificationResponse.from_notification(notification)
        for notification in notifications
    ]


@router.get(
    "/pendientes",
    response_model=PendingNotificationsResponse,
)
def count_pending_notifications(
    user: CurrentUser,
    service: NotificationService,
) -> PendingNotificationsResponse:
    """Return the current user's unread notification count."""

    count = service.contar_pendientes(
        usuario_id=user["id"],
    )

    return PendingNotificationsResponse(
        count=count,
    )


@router.get(
    "/{notification_id}",
    response_model=NotificationResponse,
)
def get_notification(
    notification_id: Annotated[int, Path(gt=0)],
    user: CurrentUser,
    service: NotificationService,
) -> NotificationResponse:
    """Return a notification owned by the current user."""

    notification = service.obtener_notificacion(
        notificacion_id=notification_id,
        usuario_id=user["id"],
    )

    if notification is None:
        raise HTTPException(
            status_code=404,
            detail="Notification not found.",
        )

    return NotificationResponse.from_notification(
        notification,
    )