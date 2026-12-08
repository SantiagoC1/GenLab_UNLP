from datetime import datetime

from pydantic import BaseModel

from app.modules.avisos.repositorio import Notificacion


class NotificationResponse(BaseModel):
    id: int
    study_id: int | None
    message: str
    is_read: bool
    created_at: datetime

    @classmethod
    def from_notification(
        cls,
        notification: Notificacion,
    ) -> "NotificationResponse":
        return cls(
            id=notification.id,
            study_id=notification.estudio_id,
            message=notification.mensaje,
            is_read=notification.leida,
            created_at=notification.creada_en,
        )


class PendingNotificationsResponse(BaseModel):
    count: int
