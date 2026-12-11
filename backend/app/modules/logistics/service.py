"""Business logic for carrier daily routes and sample pickups."""

import logging
from collections import defaultdict
from datetime import date, datetime, time
from typing import Protocol
from urllib.parse import urlsplit
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import ValidationError

from app.core.errors import BusinessRuleError
from app.integrations.avisos import AvisosIntegracion
from app.integrations.fedex import (
    FedexIntegrationError,
    FedexReal,
    FedexUncertainPickupError,
    obtener_fedex,
)
from app.modules.auditoria.service import record_audit_safely
from app.modules.logistics.errors import (
    batch_not_found_error,
    delivery_persistence_error,
    fedex_persistence_error,
    fedex_rejected_error,
    fedex_tracking_error,
    fedex_uncertain_error,
    pickup_persistence_error,
)
from app.modules.logistics.schemas import (
    BatchResponse,
    BatchStudyResponse,
    DailyRouteResponse,
    DeliveryResponse,
    DeliveryStatusResponse,
    FedexShipmentResponse,
    PickupResponse,
    RouteSampleResponse,
    RouteStopResponse,
)
from app.modules.turnos.reglas import (
    ARG,
    FERIADOS,
    motivo_sin_turnos,
)

logger = logging.getLogger(__name__)


class DailyRouteRepository(Protocol):
    def get_daily_route(
        self,
        carrier_id: str,
        route_date: str,
    ) -> dict | None: ...

    def get_route_stops(
        self,
        route_id: int,
    ) -> list[dict]: ...

    def get_route_samples(
        self,
        route_id: int,
    ) -> list[dict]: ...


class PickupRepository(Protocol):
    def register_pickup(
        self,
        carrier_id: str,
        route_date: date,
        laboratory_id: int,
    ) -> dict: ...


def get_daily_route(
    carrier_id: str,
    route_date: date,
    repository: DailyRouteRepository | None = None,
) -> DailyRouteResponse:
    if repository is None:
        from app.modules.logistics import (
            repository as real_repository,
        )

        repository = real_repository

    route = repository.get_daily_route(
        carrier_id,
        route_date.isoformat(),
    )

    if route is None:
        return DailyRouteResponse(
            date=route_date,
            stops=[],
        )

    samples_by_lab = defaultdict(list)

    for record in repository.get_route_samples(route["id"]):
        sample = record["samples"]

        samples_by_lab[record["lab_id"]].append(
            RouteSampleResponse(
                sample_id=sample["id"],
                study_id=sample["study_id"],
                volume_ml=sample["volume_ml"],
                taken_at=sample["taken_at"],
            )
        )

    stops: list[RouteStopResponse] = []

    for record in repository.get_route_stops(route["id"]):
        laboratory = record.get("extraction_labs")

        if not laboratory:
            continue

        stops.append(
            RouteStopResponse(
                laboratory_id=record["lab_id"],
                laboratory=laboratory["name"],
                address=laboratory["address"],
                province=laboratory["province"],
                position=record["position"],
                latitude=laboratory.get("latitude"),
                longitude=laboratory.get("longitude"),
                picked_up_at=record.get("picked_up_at"),
                samples=samples_by_lab[record["lab_id"]],
            )
        )

    stops.sort(key=lambda stop: stop.position)

    return DailyRouteResponse(
        id=route["id"],
        date=route_date,
        province=route["province"],
        arrived_at=route.get("arrived_at"),
        stops=stops,
    )


def register_pickup(
    carrier_id: str,
    route_date: date,
    laboratory_id: int,
    repository: PickupRepository | None = None,
) -> PickupResponse:
    """Confirm the pickup of all samples assigned to a collection stop."""

    if repository is None:
        from app.modules.logistics import (
            repository as real_repository,
        )

        repository = real_repository

    result = repository.register_pickup(
        carrier_id=carrier_id,
        route_date=route_date,
        laboratory_id=laboratory_id,
    )

    try:
        pickup = PickupResponse.model_validate(result)

    except ValidationError as error:
        logger.exception("Invalid pickup response contract")
        raise pickup_persistence_error() from error

    if pickup.laboratory_id != laboratory_id:
        logger.error("Pickup response contains an unexpected laboratory")
        raise pickup_persistence_error()

    return pickup


class DeliveryRepository(DailyRouteRepository, Protocol):
    def register_delivery(
        self,
        carrier_id: str,
        route_date: date,
    ) -> dict: ...


class BatchRepository(Protocol):
    def get_batches(self) -> list[dict]: ...

    def get_batch(
        self,
        batch_id: int,
    ) -> dict | None: ...

    def get_batch_studies(
        self,
        batch_id: int,
    ) -> list[dict]: ...


def get_delivery_status(
    carrier_id: str,
    route_date: date,
    repository: DailyRouteRepository | None = None,
) -> DeliveryStatusResponse:
    """Retrieve the current delivery status of a carrier route."""
    route = get_daily_route(
        carrier_id=carrier_id,
        route_date=route_date,
        repository=repository,
    )

    if route.id is None:
        return DeliveryStatusResponse(
            route_id=None,
            date=route_date,
            total_stops=0,
            completed_stops=0,
            can_deliver=False,
            delivered_at=None,
            study_count=None,
        )

    total_stops = len(route.stops)

    completed_stops = sum(stop.picked_up_at is not None for stop in route.stops)

    study_ids = [sample.study_id for stop in route.stops for sample in stop.samples]

    unique_study_ids = set(study_ids)

    operational_date = datetime.now(ZoneInfo("America/Argentina/Buenos_Aires")).date()

    can_deliver = (
        route.arrived_at is None
        and route_date <= operational_date
        and total_stops > 0
        and completed_stops == total_stops
        and all(stop.samples for stop in route.stops)
        and len(study_ids) == len(unique_study_ids)
    )

    return DeliveryStatusResponse(
        route_id=route.id,
        date=route_date,
        total_stops=total_stops,
        completed_stops=completed_stops,
        can_deliver=can_deliver,
        delivered_at=route.arrived_at,
        study_count=len(unique_study_ids),
    )


URGENT_BATCH_ROLE = "administrativo_laboratorio"


def notify_urgent_batches(
    batch_ids: list[int],
    repository: DeliveryRepository,
    avisos: AvisosIntegracion,
) -> None:
    """Tell the lab administrators that a batch closed early because of a Pompe urgente study.

    Best effort: the delivery is already saved, so a failure here is only logged. The event key
    is per batch, so repeating the call does not notify anybody twice.
    """
    from app.modules.presupuesto_pago.paciente import notify_role_safely

    for batch_id in batch_ids:
        try:
            batch = repository.get_batch(batch_id)
            if batch is None or batch.get("closure_reason") != "pompe_urgent":
                continue
            urgent = [s for s in repository.get_batch_studies(batch_id) if s["pompe_urgent"]]
            if not urgent:
                continue
            notified = notify_role_safely(
                integration=avisos,
                role=URGENT_BATCH_ROLE,
                message=(
                    f"El lote #{batch_id} se cerró antes de completarse por un estudio con "
                    "prioridad Pompe urgente. Ya se puede programar su retiro con FedEx."
                ),
                study_id=urgent[0]["id"],
                event_key=f"urgent-batch-closed-{batch_id}",
            )
            if not notified:
                logger.warning("The urgent batch %s notice could not be confirmed", batch_id)
        except Exception:
            logger.exception("Unable to notify the urgent batch %s", batch_id)


def register_delivery(
    carrier_id: str,
    route_date: date,
    repository: DeliveryRepository | None = None,
    avisos: AvisosIntegracion | None = None,
) -> DeliveryResponse:
    """Confirm delivery using the atomic persistence operation."""
    if repository is None:
        from app.modules.logistics import (
            repository as real_repository,
        )

        repository = real_repository

    result = repository.register_delivery(
        carrier_id=carrier_id,
        route_date=route_date,
    )

    try:
        delivery = DeliveryResponse.model_validate(result)

    except ValidationError as error:
        logger.exception("Invalid delivery response contract")
        raise delivery_persistence_error() from error

    if delivery.date != route_date:
        logger.error("Delivery response contains an unexpected date")
        raise delivery_persistence_error()

    if not delivery.batch_ids:
        logger.error("Delivery response contains no assigned batches")
        raise delivery_persistence_error()

    if len(delivery.batch_ids) != len(set(delivery.batch_ids)):
        logger.error("Delivery response contains duplicate batch IDs")
        raise delivery_persistence_error()

    for batch_id in delivery.batch_ids:
        record_audit_safely(
            "lote", str(batch_id), "modificacion", carrier_id, {"cambio": "entrega_de_muestras"}
        )

    if avisos is not None:
        notify_urgent_batches(delivery.batch_ids, repository, avisos)

    return delivery


def get_batches(
    repository: BatchRepository | None = None,
) -> list[BatchResponse]:
    """Retrieve persisted batches and their integration status."""
    if repository is None:
        from app.modules.logistics import (
            repository as real_repository,
        )

        repository = real_repository

    batches: list[BatchResponse] = []

    for batch in repository.get_batches():
        studies = repository.get_batch_studies(batch["id"])

        has_permit = bool(batch.get("permit_pdf_path"))

        request_status = batch.get("fedex_request_status")

        is_urgent = batch.get("closure_reason") == "pompe_urgent" or any(
            study["pompe_urgent"] for study in studies
        )

        started_at = batch.get("authorization_started_at")

        authorization_pending = batch["state"] == "Cerrado" and _is_authorization_pending(
            started_at
        )

        authorization_expired = (
            batch["state"] == "Cerrado" and started_at is not None and not authorization_pending
        )

        authorization_error = batch.get("authorization_error")

        if authorization_expired:
            authorization_error = (
                "La autorización anterior se interrumpió "
                "o superó el tiempo permitido. "
                "Podés volver a solicitarla."
            )

        can_authorize = (
            batch["state"] == "Cerrado"
            and bool(studies)
            and not batch.get("authorized_at")
            and not batch.get("permit_pdf_path")
            and not authorization_pending
        )

        can_schedule_pickup = (
            batch["state"] == "Autorizado"
            and has_permit
            and bool(studies)
            and not batch.get("fedex_url")
            and not batch.get("fedex_pickup_id")
            and request_status in (None, "rejected")
        )

        batches.append(
            BatchResponse(
                id=batch["id"],
                state=batch["state"],
                study_count=len(studies),
                is_urgent=is_urgent,
                closure_reason=batch.get("closure_reason"),
                created_at=batch["created_at"],
                closed_at=batch.get("closed_at"),
                authorized_at=batch.get("authorized_at"),
                authorization_started_at=(started_at if authorization_pending else None),
                has_csv=bool(batch.get("csv_path")),
                has_permit=has_permit,
                authorization_error=authorization_error,
                can_authorize=can_authorize,
                can_schedule_pickup=can_schedule_pickup,
                scheduled_pickup_at=batch.get("pickup_at"),
                collected_at=batch.get("collected_at"),
                fedex_url=batch.get("fedex_url"),
                fedex_request_status=request_status,
                fedex_request_error=batch.get("fedex_request_error"),
            )
        )

    return batches


def get_batch_studies(
    batch_id: int,
    repository: BatchRepository | None = None,
) -> list[BatchStudyResponse]:
    """Retrieve studies belonging to an existing batch."""
    if repository is None:
        from app.modules.logistics import (
            repository as real_repository,
        )

        repository = real_repository

    batch = repository.get_batch(batch_id)

    if batch is None:
        raise batch_not_found_error()

    return [
        BatchStudyResponse.model_validate(study) for study in repository.get_batch_studies(batch_id)
    ]


CENTRAL_LABORATORY_ADDRESS = "Calle 62 N.º 555, La Plata, Buenos Aires"


class FedexRepository(Protocol):
    def get_batch(
        self,
        batch_id: int,
    ) -> dict | None: ...

    def begin_fedex_pickup_request(
        self,
        batch_id: int,
        pickup_at: str,
    ) -> dict: ...

    def complete_fedex_pickup_request(
        self,
        batch_id: int,
        request_started_at: str,
        pickup_id: str,
        tracking_url: str,
    ) -> dict: ...

    def fail_fedex_pickup_request(
        self,
        batch_id: int,
        request_started_at: str,
        request_status: str,
        error_message: str,
    ) -> dict: ...

    def confirm_fedex_collection(
        self,
        batch_id: int,
        pickup_id: str,
        changed_by: str | None = None,
    ) -> dict: ...


def get_fedex_holidays() -> list[str]:
    """Return the configured national holidays."""
    return [holiday.isoformat() for holiday in sorted(FERIADOS)]


def validate_fedex_pickup_date(
    scheduled_at: datetime,
    current_time: datetime | None = None,
) -> datetime:
    """Validate the pickup date using Argentine local time."""
    if scheduled_at.tzinfo is None or scheduled_at.utcoffset() is None:
        raise BusinessRuleError(
            "La fecha debe incluir una zona horaria.",
            status_code=422,
            code="invalid_pickup_timezone",
        )

    local_pickup = scheduled_at.astimezone(ARG)

    now = current_time.astimezone(ARG) if current_time is not None else datetime.now(ARG)

    if local_pickup <= now:
        raise BusinessRuleError(
            "La fecha del retiro debe ser futura.",
            status_code=422,
            code="invalid_pickup_date",
        )

    if motivo_sin_turnos(local_pickup.date()):
        raise BusinessRuleError(
            "El retiro debe programarse en un día hábil.",
            status_code=422,
            code="invalid_pickup_business_day",
        )

    # The last valid minute is 17:59: 18:00 is the closing time and is left out.
    if not (time(9, 0) <= local_pickup.time() < time(18, 0)):
        raise BusinessRuleError(
            "El horario debe estar entre las 9:00 y las 17:59.",
            status_code=422,
            code="invalid_pickup_time",
        )

    if local_pickup.second or local_pickup.microsecond:
        raise BusinessRuleError(
            "El horario debe expresarse en horas y minutos.",
            status_code=422,
            code="invalid_pickup_precision",
        )

    return local_pickup


def _build_fedex_shipment(
    batch: dict,
) -> FedexShipmentResponse:
    """Build the public shipment response."""
    if batch["state"] not in (
        "RetiroProgramado",
        "EnViajeACorea",
    ):
        raise fedex_persistence_error()

    return FedexShipmentResponse(
        batch_id=batch["id"],
        scheduled_pickup_at=batch["pickup_at"],
        collected_at=batch.get("collected_at"),
        status=("Retirado" if batch["state"] == "EnViajeACorea" else "Programado"),
        tracking_url=batch["fedex_url"],
    )


def _record_fedex_failure(
    repository: FedexRepository,
    batch_id: int,
    request_started_at: str,
    request_status: str,
    error_message: str,
) -> None:
    """Record an external failure without allowing unsafe retries."""
    try:
        repository.fail_fedex_pickup_request(
            batch_id=batch_id,
            request_started_at=request_started_at,
            request_status=request_status,
            error_message=error_message,
        )

    except Exception as error:
        logger.exception("Unable to persist FedEx request failure")
        raise fedex_uncertain_error() from error


def schedule_fedex_pickup(
    batch_id: int,
    scheduled_at: datetime,
    repository: FedexRepository | None = None,
    integration: FedexReal | None = None,
    user_id: str | None = None,
) -> FedexShipmentResponse:
    """Schedule a real FedEx pickup after reserving its request."""
    local_pickup = validate_fedex_pickup_date(scheduled_at)

    if repository is None:
        from app.modules.logistics import (
            repository as real_repository,
        )

        repository = real_repository

    if integration is None:
        try:
            integration = obtener_fedex()

        except FedexIntegrationError as error:
            raise fedex_tracking_error() from error

    if not isinstance(integration, FedexReal):
        raise BusinessRuleError(
            "La integración real de FedEx no está habilitada.",
            status_code=503,
            code="fedex_real_integration_required",
        )

    reservation = repository.begin_fedex_pickup_request(
        batch_id=batch_id,
        pickup_at=local_pickup.isoformat(),
    )

    request_started_at = reservation["fedex_request_started_at"]

    try:
        tracking_url = integration.programar_retiro(
            dia=local_pickup.date().isoformat(),
            hora=local_pickup.strftime("%H:%M"),
            lugar=CENTRAL_LABORATORY_ADDRESS,
        )

    except FedexUncertainPickupError as error:
        _record_fedex_failure(
            repository=repository,
            batch_id=batch_id,
            request_started_at=request_started_at,
            request_status="uncertain",
            error_message=str(error),
        )

        raise fedex_uncertain_error() from error

    except FedexIntegrationError as error:
        _record_fedex_failure(
            repository=repository,
            batch_id=batch_id,
            request_started_at=request_started_at,
            request_status="rejected",
            error_message=str(error),
        )

        raise fedex_rejected_error() from error

    try:
        pickup_id = str(UUID(urlsplit(tracking_url).path.rsplit("/", 1)[-1]))

        completed_batch = repository.complete_fedex_pickup_request(
            batch_id=batch_id,
            request_started_at=request_started_at,
            pickup_id=pickup_id,
            tracking_url=tracking_url,
        )

    except Exception as error:
        logger.exception("FedEx pickup was created but could not be persisted")

        _record_fedex_failure(
            repository=repository,
            batch_id=batch_id,
            request_started_at=request_started_at,
            request_status="uncertain",
            error_message=("External pickup creation could not be persisted"),
        )

        raise fedex_uncertain_error() from error

    record_audit_safely(
        "lote",
        str(batch_id),
        "modificacion",
        user_id,
        {"cambio": "retiro_programado", "retiro": local_pickup.isoformat()},
    )

    return _build_fedex_shipment(completed_batch)


def refresh_fedex_pickup(
    batch_id: int,
    repository: FedexRepository | None = None,
    integration: FedexReal | None = None,
    user_id: str | None = None,
) -> FedexShipmentResponse:
    """Retrieve the external status and confirm collection if needed."""
    if repository is None:
        from app.modules.logistics import (
            repository as real_repository,
        )

        repository = real_repository

    batch = repository.get_batch(batch_id)

    if batch is None:
        raise batch_not_found_error()

    if batch["state"] == "EnViajeACorea":
        return _build_fedex_shipment(batch)

    if (
        batch["state"] != "RetiroProgramado"
        or batch.get("fedex_request_status") != "confirmed"
        or not batch.get("fedex_pickup_id")
        or not batch.get("fedex_url")
    ):
        raise BusinessRuleError(
            "El lote no tiene un retiro confirmado por FedEx.",
            status_code=409,
            code="fedex_pickup_not_scheduled",
        )

    try:
        if integration is None:
            integration = obtener_fedex()

        if not isinstance(integration, FedexReal):
            raise FedexIntegrationError("Real FedEx integration is required")

        external_status = integration.consultar_estado(batch["fedex_url"])

    except FedexIntegrationError as error:
        raise fedex_tracking_error() from error

    if external_status == "PROGRAMADO":
        return _build_fedex_shipment(batch)

    if external_status != "RETIRADO":
        raise fedex_tracking_error()

    collected_batch = repository.confirm_fedex_collection(
        batch_id=batch_id,
        pickup_id=batch["fedex_pickup_id"],
        changed_by=None,
    )

    record_audit_safely(
        "lote", str(batch_id), "modificacion", user_id, {"cambio": "retirado_por_fedex"}
    )

    return _build_fedex_shipment(collected_batch)


AUTHORIZATION_TIMEOUT_SECONDS = 120


def _parse_authorization_timestamp(
    value: str | datetime,
) -> datetime:
    """Normalize an authorization timestamp to UTC."""
    from datetime import UTC

    if isinstance(value, datetime):
        timestamp = value
    else:
        timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))

    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise ValueError("Authorization timestamp requires a timezone")

    return timestamp.astimezone(UTC)


def _is_authorization_pending(
    started_at: str | datetime | None,
    current_time: datetime | None = None,
) -> bool:
    """Determine whether an authorization reservation is active."""
    from datetime import UTC, timedelta

    if started_at is None:
        return False

    timestamp = _parse_authorization_timestamp(started_at)

    now = (
        _parse_authorization_timestamp(current_time)
        if current_time is not None
        else datetime.now(UTC)
    )

    return now < (timestamp + timedelta(seconds=AUTHORIZATION_TIMEOUT_SECONDS))


def _build_authorization_document_paths(
    batch_id: int,
    started_at: str | datetime,
) -> tuple[str, str]:
    """Build isolated document paths for an authorization attempt."""
    timestamp = _parse_authorization_timestamp(started_at)

    attempt_id = timestamp.strftime("%Y%m%dT%H%M%S%fZ")

    prefix = f"batches/{batch_id}/attempts/{attempt_id}"

    return (
        f"{prefix}/patients.csv",
        f"{prefix}/permit.pdf",
    )


def _build_batch_authorization_response(
    batch: dict,
) -> dict:
    """Build a response from a confirmed batch authorization."""
    if (
        batch["state"]
        not in (
            "Autorizado",
            "RetiroProgramado",
            "EnViajeACorea",
        )
        or not batch.get("authorized_at")
        or not batch.get("csv_path")
        or not batch.get("permit_pdf_path")
    ):
        raise BusinessRuleError(
            "No se pudo verificar la autorización del lote.",
            status_code=503,
            code="batch_authorization_uncertain",
        )

    return {
        "batch_id": batch["id"],
        "state": batch["state"],
        "authorized_at": batch["authorized_at"],
        "has_csv": True,
        "has_permit": True,
    }


def _is_valid_batch_document_path(
    batch_id: int,
    path: str,
    filename: str,
) -> bool:
    """Validate current and legacy authorized document paths."""
    import re

    if path == f"batches/{batch_id}/{filename}":
        return True

    pattern = (
        rf"batches/{batch_id}/attempts/"
        rf"[0-9]{{8}}T[0-9]{{12}}Z/"
        rf"{re.escape(filename)}"
    )

    return re.fullmatch(pattern, path) is not None


def authorize_closed_batch(batch_id: int, user_id: str | None = None) -> dict:
    """Request and persist a simulated Ministry authorization."""
    from app.modules.logistics import repository
    from app.modules.logistics.ministry import (
        generate_patient_csv,
        request_authorization,
    )

    try:
        batch = repository.get_batch(batch_id)

    except Exception as error:
        logger.error(
            "Unable to retrieve batch %s",
            batch_id,
        )

        raise BusinessRuleError(
            "No se pudo consultar el lote.",
            status_code=503,
            code="batch_retrieval_failed",
        ) from error

    if batch is None:
        raise batch_not_found_error()

    if batch.get("authorized_at") and batch.get("csv_path") and batch.get("permit_pdf_path"):
        return _build_batch_authorization_response(batch)

    if batch["state"] != "Cerrado":
        raise BusinessRuleError(
            "Solo se pueden autorizar lotes cerrados.",
            status_code=409,
            code="batch_not_closed",
        )

    try:
        reservation = repository.begin_batch_authorization(batch_id)

    except Exception as error:
        database_message = str(error)

        if "Batch authorization already started" in database_message:
            raise BusinessRuleError(
                "El Ministerio ya está evaluando este lote.",
                status_code=409,
                code="batch_authorization_in_progress",
            ) from error

        if "Batch has no studies" in database_message:
            raise BusinessRuleError(
                "No se puede autorizar un lote sin estudios.",
                status_code=409,
                code="empty_batch",
            ) from error

        try:
            current_batch = repository.get_batch(batch_id)

        except Exception:
            current_batch = None

        if (
            current_batch
            and current_batch.get("authorized_at")
            and current_batch.get("csv_path")
            and current_batch.get("permit_pdf_path")
        ):
            return _build_batch_authorization_response(current_batch)

        logger.error(
            "Unable to reserve authorization for batch %s",
            batch_id,
        )

        raise BusinessRuleError(
            "No se pudo iniciar la autorización del lote. "
            "Actualizá la información antes de volver a intentarlo.",
            status_code=503,
            code="batch_authorization_reservation_failed",
        ) from error

    started_at = reservation["authorization_started_at"]

    csv_path, permit_path = _build_authorization_document_paths(
        batch_id=batch_id,
        started_at=started_at,
    )

    attempted_paths: list[str] = []

    try:
        patients = repository.get_batch_patients(batch_id)

        if not patients:
            raise RuntimeError("Batch has no patients")

        csv_content = generate_patient_csv(patients)

        attempted_paths.append(csv_path)

        repository.upload_batch_document(
            path=csv_path,
            content=csv_content,
            content_type="text/csv",
        )

        permit_content = request_authorization(
            batch_id=batch_id,
            csv_content=csv_content,
        )

        if not permit_content.startswith(b"%PDF-"):
            raise RuntimeError("Invalid permit PDF")

        attempted_paths.append(permit_path)

        repository.upload_batch_document(
            path=permit_path,
            content=permit_content,
            content_type="application/pdf",
        )

        authorized_batch = repository.authorize_batch(
            batch_id=batch_id,
            started_at=started_at,
            csv_path=csv_path,
            permit_pdf_path=permit_path,
        )

    except Exception as error:
        logger.error(
            "Batch authorization failed for batch %s",
            batch_id,
        )

        try:
            current_batch = repository.get_batch(batch_id)

        except Exception as verification_error:
            logger.error(
                "Unable to verify authorization for batch %s",
                batch_id,
            )

            raise BusinessRuleError(
                "No se pudo confirmar el resultado de la autorización. Actualizá la información.",
                status_code=503,
                code="batch_authorization_uncertain",
            ) from verification_error

        if (
            current_batch
            and current_batch.get("authorized_at")
            and current_batch.get("csv_path") == csv_path
            and current_batch.get("permit_pdf_path") == permit_path
        ):
            return _build_batch_authorization_response(current_batch)

        try:
            repository.record_authorization_error(
                batch_id=batch_id,
                started_at=started_at,
                message=("Ocurrió un error técnico durante la autorización ministerial."),
            )

        except Exception as recovery_error:
            logger.error(
                "Unable to release authorization for batch %s",
                batch_id,
            )

            try:
                current_batch = repository.get_batch(batch_id)

            except Exception:
                current_batch = None

            if (
                current_batch
                and current_batch.get("authorized_at")
                and current_batch.get("csv_path")
                and current_batch.get("permit_pdf_path")
            ):
                return _build_batch_authorization_response(current_batch)

            raise BusinessRuleError(
                "No se pudo confirmar la recuperación de la "
                "autorización. Actualizá la información.",
                status_code=503,
                code="batch_authorization_recovery_failed",
            ) from recovery_error

        try:
            repository.remove_batch_documents(attempted_paths)

        except Exception:
            logger.warning(
                "Unable to remove failed authorization documents for batch %s",
                batch_id,
            )

        raise BusinessRuleError(
            "Ocurrió un error técnico durante la autorización. Volvé a intentarlo.",
            status_code=503,
            code="batch_authorization_failed",
        ) from error

    record_audit_safely(
        "lote", str(batch_id), "autorizacion", user_id, {"cambio": "autorizacion_ministerio"}
    )

    return _build_batch_authorization_response(authorized_batch)


def get_authorized_batch_document(
    batch_id: int,
    document_type: str,
) -> tuple[bytes, str, str]:
    """Retrieve a private document from an authorized batch."""
    from app.modules.logistics import repository

    document_types = {
        "csv": (
            "csv_path",
            "patients.csv",
            "text/csv",
            f"GenLab-lote-{batch_id}-pacientes.csv",
        ),
        "permit": (
            "permit_pdf_path",
            "permit.pdf",
            "application/pdf",
            f"GenLab-lote-{batch_id}-permiso.pdf",
        ),
    }

    if document_type not in document_types:
        raise BusinessRuleError(
            "El tipo de documento no es válido.",
            status_code=422,
            code="invalid_batch_document_type",
        )

    try:
        batch = repository.get_batch(batch_id)

    except Exception as error:
        logger.error(
            "Unable to retrieve batch %s",
            batch_id,
        )

        raise BusinessRuleError(
            "No se pudo consultar el lote.",
            status_code=503,
            code="batch_retrieval_failed",
        ) from error

    if batch is None:
        raise batch_not_found_error()

    field, stored_filename, media_type, filename = document_types[document_type]

    path = batch.get(field)

    if (
        batch["state"]
        not in (
            "Autorizado",
            "RetiroProgramado",
            "EnViajeACorea",
        )
        or not batch.get("authorized_at")
        or not path
    ):
        raise BusinessRuleError(
            "El documento solicitado todavía no está disponible.",
            status_code=404,
            code="batch_document_not_available",
        )

    if not _is_valid_batch_document_path(
        batch_id=batch_id,
        path=path,
        filename=stored_filename,
    ):
        raise BusinessRuleError(
            "No se pudo verificar el documento solicitado.",
            status_code=503,
            code="invalid_batch_document_path",
        )

    try:
        content = repository.download_batch_document(path)

        if not content:
            raise RuntimeError("Empty batch document")

        if document_type == "permit" and not content.startswith(b"%PDF-"):
            raise RuntimeError("Invalid permit PDF")

    except Exception as error:
        logger.error(
            "Unable to download document for batch %s",
            batch_id,
        )

        raise BusinessRuleError(
            "No se pudo descargar el documento solicitado.",
            status_code=503,
            code="batch_document_download_failed",
        ) from error

    return content, media_type, filename
