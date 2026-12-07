"""Daily logistics notifications and persistent delivery integration."""

from datetime import date

from app.core.enums import Rol
from app.modules.avisos.servicio import ServicioAvisos
from app.modules.logistics import repository
from app.modules.logistics.generation import is_business_day


def build_daily_event_key(route_date: date) -> str:
    """Return the stable event identifier for a daily notification."""
    return f"logistics-daily-route-{route_date.isoformat()}"


def build_route_available_message(route_date: date) -> str:
    """Build the message for a route containing collection stops."""
    formatted_date = route_date.strftime("%d/%m/%Y")

    return (
        "Su recorrido de recolección correspondiente al "
        f"{formatted_date} se encuentra disponible. "
        "Ingrese a GenLab para consultar el orden de los "
        "laboratorios y las muestras que deberá recolectar."
    )


def build_empty_route_message(route_date: date) -> str:
    """Build the message for a business day without pending samples."""
    formatted_date = route_date.strftime("%d/%m/%Y")

    return (
        "No hay muestras pendientes de recolección "
        f"en su provincia para el día {formatted_date}."
    )


def build_non_business_day_message(route_date: date) -> str:
    """Build the message for a day without collection activities."""
    formatted_date = route_date.strftime("%d/%m/%Y")

    return (
        "No se realizarán recolecciones de muestras "
        f"durante el día {formatted_date} "
        "por tratarse de un día no hábil."
    )


def build_daily_notification_message(
    route_date: date,
    business_day: bool,
    has_stops: bool = False,
) -> str:
    """Select the notification corresponding to the daily route."""

    if not business_day:
        return build_non_business_day_message(route_date)

    if has_stops:
        return build_route_available_message(route_date)

    return build_empty_route_message(route_date)


class LogisticsNotificationService:
    """Send persistent daily notifications to eligible carriers."""

    def __init__(
        self,
        notifications: ServicioAvisos,
    ) -> None:
        self.notifications = notifications

    def notify_daily_route(
        self,
        carrier_id: str,
        route_date: date,
    ) -> bool:
        """Notify a carrier using the persisted daily route."""

        active_carriers = repository.get_active_carriers()

        eligible = any(
            str(carrier["id"]) == carrier_id
            for carrier in active_carriers
        )

        if not eligible:
            raise ValueError(
                "The carrier is not eligible for daily notifications."
            )

        recipient = self.notifications.obtener_destinatario(
            carrier_id
        )

        if recipient.rol != Rol.TRANSPORTISTA:
            raise ValueError(
                "The recipient is not a carrier."
            )

        if recipient.bloqueado:
            return False

        business_day = is_business_day(route_date)
        has_stops = False

        if business_day:
            route = repository.get_daily_route(
                carrier_id,
                route_date,
            )

            if route is None:
                raise LookupError(
                    "The daily route has not been generated."
                )

            stops = repository.get_route_stops(
                route["id"]
            )

            has_stops = bool(stops)

        message = build_daily_notification_message(
            route_date=route_date,
            business_day=business_day,
            has_stops=has_stops,
        )

        event_key = build_daily_event_key(
            route_date
        )

        return self.notifications.notify_user(
            recipient=recipient.email,
            message=message,
            event_key=event_key,
        )