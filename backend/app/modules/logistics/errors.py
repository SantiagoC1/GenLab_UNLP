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

_DELIVERY_ERRORS: dict[str, tuple[int, str, str]] = {
    "Invalid delivery parameters": (
        400,
        "invalid_delivery_parameters",
        "Los parámetros de la entrega no son válidos.",
    ),
    "Carrier is not authorized": (
        403,
        "carrier_not_authorized",
        "El transportista no está autorizado.",
    ),
    "Daily route not found": (
        404,
        "daily_route_not_found",
        "No se encontró un recorrido para la fecha indicada.",
    ),
    "Daily route has already been delivered": (
        409,
        "daily_route_already_delivered",
        "La entrega ya fue registrada.",
    ),
    "Future route cannot be delivered": (
        409,
        "future_route_delivery",
        "No se puede entregar un recorrido futuro.",
    ),
    "Daily route has no stops": (
        409,
        "daily_route_without_stops",
        "El recorrido no tiene laboratorios asignados.",
    ),
    "Route pickups are pending": (
        409,
        "route_pickups_pending",
        "Todavía hay retiros de muestras pendientes.",
    ),
    "Collection stop has no assigned samples": (
        409,
        "collection_stop_without_samples",
        "Un laboratorio del recorrido no tiene muestras asignadas.",
    ),
    "Duplicate study samples in daily route": (
        409,
        "duplicate_study_samples",
        "El recorrido contiene muestras duplicadas de un estudio.",
    ),
    "Study is not ready for delivery": (
        409,
        "study_not_ready_for_delivery",
        "Uno de los estudios no está listo para ser entregado.",
    ),
    "Study already belongs to a batch": (
        409,
        "study_already_assigned_to_batch",
        "Uno de los estudios ya pertenece a un lote.",
    ),
    "Sample already collected through another route": (
        409,
        "sample_already_collected",
        "Una muestra fue retirada mediante otro recorrido.",
    ),
    "Open batch has reached its capacity": (
        409,
        "batch_capacity_exceeded",
        "El lote abierto alcanzó su capacidad máxima.",
    ),
    "Concurrent study state change": (
        409,
        "concurrent_study_state_change",
        "El estado de un estudio cambió durante la entrega.",
    ),
    "Concurrent study batch assignment": (
        409,
        "concurrent_batch_assignment",
        "La asignación de un estudio cambió durante la entrega.",
    ),
    "Concurrent batch state change": (
        409,
        "concurrent_batch_state_change",
        "El estado de un lote cambió durante la entrega.",
    ),
    "Daily route has no samples": (
        409,
        "daily_route_without_samples",
        "El recorrido no contiene muestras.",
    ),
    "Concurrent delivery confirmation": (
        409,
        "concurrent_delivery_confirmation",
        "La entrega fue modificada por otra operación.",
    ),
}


def delivery_persistence_error() -> BusinessRuleError:
    return BusinessRuleError(
        "No se pudo registrar la entrega de muestras.",
        status_code=500,
        code="delivery_persistence_error",
    )


def translate_delivery_error(error: APIError) -> BusinessRuleError:
    message = str(error.message).strip()
    definition = _DELIVERY_ERRORS.get(message)

    if definition is None:
        return delivery_persistence_error()

    status_code, code, detail = definition

    return BusinessRuleError(
        detail,
        status_code=status_code,
        code=code,
    )


def batch_not_found_error() -> BusinessRuleError:
    return BusinessRuleError(
        "No se encontró el lote.",
        status_code=404,
        code="batch_not_found",
    )

_FEDEX_ERRORS: dict[str, tuple[int, str, str]] = {
    "Invalid batch ID": (
        422,
        "invalid_batch_id",
        "El identificador del lote no es válido.",
    ),
    "Batch not found": (
        404,
        "batch_not_found",
        "No se encontró el lote.",
    ),
    "Pickup must be scheduled in the future": (
        422,
        "invalid_pickup_date",
        "La fecha del retiro debe ser futura.",
    ),
    "Pickup must be scheduled on a business day": (
        422,
        "invalid_pickup_business_day",
        "El retiro debe programarse en un día hábil.",
    ),
    "Pickup time is outside the allowed range": (
        422,
        "invalid_pickup_time",
        "El horario del retiro debe estar entre las 9:00 y las 18:00.",
    ),
    "Batch is not authorized": (
        409,
        "batch_not_authorized",
        "El lote todavía no está autorizado.",
    ),
    "Batch does not have an authorization permit": (
        409,
        "batch_permit_required",
        "El lote no cuenta con el permiso del Ministerio.",
    ),
    "Batch already has a FedEx pickup": (
        409,
        "fedex_pickup_already_exists",
        "El lote ya tiene un retiro programado.",
    ),
    "Batch already has an active FedEx request": (
        409,
        "fedex_request_already_active",
        "Existe una solicitud de retiro pendiente de confirmación.",
    ),
    "Batch does not contain studies": (
        409,
        "empty_batch",
        "El lote no contiene estudios.",
    ),
    "Active FedEx request not found": (
        409,
        "fedex_request_not_found",
        "No se encontró una solicitud de retiro activa.",
    ),
    "FedEx pickup ID does not match": (
        409,
        "fedex_pickup_mismatch",
        "El retiro no corresponde al lote seleccionado.",
    ),
    "Batch does not have a scheduled pickup": (
        409,
        "fedex_pickup_not_scheduled",
        "El lote no tiene un retiro programado.",
    ),
    "FedEx pickup request is not confirmed": (
        409,
        "fedex_request_not_confirmed",
        "La programación del retiro no está confirmada.",
    ),
    "Scheduled pickup time has not been reached": (
        409,
        "fedex_pickup_not_due",
        "Todavía no se alcanzó el horario programado.",
    ),
}


def fedex_persistence_error() -> BusinessRuleError:
    """Return a safe error for FedEx persistence failures."""
    return BusinessRuleError(
        "No se pudo verificar la operación de FedEx. "
        "Actualizá el lote antes de realizar otra solicitud.",
        status_code=500,
        code="fedex_persistence_error",
    )


def translate_fedex_error(
    error: APIError,
) -> BusinessRuleError:
    """Translate known FedEx database errors."""
    if error.code != "P0001":
        return fedex_persistence_error()

    message = str(error.message or "").strip()

    definition = _FEDEX_ERRORS.get(message)

    if definition is not None:
        status_code, code, detail = definition

        return BusinessRuleError(
            detail,
            status_code=status_code,
            code=code,
        )

    if (
        message.startswith("Study ")
        and message.endswith(" is not ready for shipment")
    ):
        return BusinessRuleError(
            "Uno de los estudios no está listo para su envío.",
            status_code=409,
            code="study_not_ready_for_shipment",
        )

    if message.startswith(
        "Concurrent state change for study "
    ):
        return BusinessRuleError(
            "El estado de un estudio cambió durante la operación.",
            status_code=409,
            code="concurrent_study_state_change",
        )

    return fedex_persistence_error()


def fedex_rejected_error() -> BusinessRuleError:
    """Return an error for a rejected external pickup request."""
    return BusinessRuleError(
        "FedEx rechazó la solicitud de retiro.",
        status_code=502,
        code="fedex_request_rejected",
    )


def fedex_uncertain_error() -> BusinessRuleError:
    """Prevent retries when external pickup creation is uncertain."""
    return BusinessRuleError(
        "No se pudo confirmar si FedEx creó el retiro. "
        "No vuelvas a programarlo hasta verificar la solicitud.",
        status_code=409,
        code="fedex_request_uncertain",
    )


def fedex_tracking_error() -> BusinessRuleError:
    """Return an error when external tracking is unavailable."""
    return BusinessRuleError(
        "No se pudo consultar el estado del retiro en FedEx.",
        status_code=502,
        code="fedex_tracking_unavailable",
    )