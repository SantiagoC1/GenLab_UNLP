"""Business logic for carrier daily routes and sample pickups."""

import logging
from collections import defaultdict
from datetime import date
from typing import Protocol

from pydantic import ValidationError

from app.modules.logistics.errors import pickup_persistence_error
from app.modules.logistics.schemas import (
    DailyRouteResponse,
    PickupResponse,
    RouteSampleResponse,
    RouteStopResponse,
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

    for record in repository.get_route_samples(
        route["id"]
    ):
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

    for record in repository.get_route_stops(
        route["id"]
    ):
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