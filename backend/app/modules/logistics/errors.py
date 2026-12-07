"""Error translation for logistics database operations."""

from postgrest.exceptions import APIError

from app.core.errors import BusinessRuleError


PICKUP_ERRORS = {
    "Invalid pickup parameters": (
        422,
        "invalid_pickup_parameters",
        "Los datos del retiro no son válidos.",
    ),
    "Carrier is not authorized": (
        403,
        "carrier_not_authorized",
        "El transportista no está habilitado para realizar el retiro.",
    ),
    "Daily route not found": (
        404,
        "daily_route_not_found",
        "No se encontró el recorrido asignado.",
    ),
    "Pickup requires the current daily route": (
        409,
        "outdated_daily_route",
        "Solo se pueden confirmar retiros del recorrido del día actual.",
    ),
    "Daily route has already been delivered": (
        409,
        "daily_route_already_delivered",
        "El recorrido ya fue entregado al laboratorio central.",
    ),
    "Collection stop not found": (
        404,
        "collection_stop_not_found",
        "El laboratorio no pertenece al recorrido asignado.",
    ),
    "Pickup has already been confirmed": (
        409,
        "pickup_already_confirmed",
        "El retiro de este laboratorio ya fue confirmado.",
    ),
    "Previous collection stops are pending": (
        409,
        "previous_stops_pending",
        "Debés completar las paradas anteriores del recorrido.",
    ),
    "Collection stop has no assigned samples": (
        409,
        "collection_stop_without_samples",
        "La parada no tiene muestras asignadas.",
    ),
    "Study is not ready for pickup": (
        409,
        "study_not_ready_for_pickup",
        "Uno de los estudios no se encuentra listo para retirar.",
    ),
    "Invalid sample appointment": (
        409,
        "invalid_sample_appointment",
        "Una de las muestras no tiene un turno de extracción válido.",
    ),
    "Laboratory does not belong to route province": (
        409,
        "invalid_laboratory_province",
        "El laboratorio no pertenece a la provincia del recorrido.",
    ),
    "Sample already collected or reassigned": (
        409,
        "sample_already_collected_or_reassigned",
        "Una de las muestras ya fue retirada o reasignada.",
    ),
    "Sample appointment has been superseded": (
        409,
        "sample_appointment_superseded",
        "Una de las muestras corresponde a un turno reemplazado.",
    ),
    "Sample has been superseded": (
        409,
        "sample_superseded",
        "Una de las muestras fue reemplazada por una extracción posterior.",
    ),
    "Study has unresolved resampling": (
        409,
        "unresolved_resampling",
        "Uno de los estudios tiene un remuestreo pendiente.",
    ),
    "Sample is incompatible with resampling": (
        409,
        "sample_incompatible_with_resampling",
        "Una de las muestras no corresponde al último remuestreo.",
    ),
    "Concurrent study state change": (
        409,
        "concurrent_study_state_change",
        "El estado de uno de los estudios cambió durante el retiro.",
    ),
    "Concurrent pickup confirmation": (
        409,
        "concurrent_pickup_confirmation",
        "El retiro fue confirmado por otra operación.",
    ),
}


def pickup_persistence_error() -> BusinessRuleError:
    """Return a safe error for unexpected persistence failures."""
    return BusinessRuleError(
        "No se pudo verificar la confirmación del retiro. "
        "Actualizá el recorrido antes de volver a intentarlo.",
        status_code=500,
        code="pickup_persistence_error",
    )


def translate_pickup_error(error: APIError) -> BusinessRuleError:
    """Translate known PostgreSQL pickup errors into domain errors."""

    if error.code != "P0001":
        return pickup_persistence_error()

    message = error.message or ""

    for database_message, error_definition in PICKUP_ERRORS.items():
        if (
            message == database_message
            or message.startswith(f"{database_message}: ")
        ):
            status_code, code, user_message = error_definition

            return BusinessRuleError(
                user_message,
                status_code=status_code,
                code=code,
            )

    return pickup_persistence_error()