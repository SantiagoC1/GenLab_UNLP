"""Daily collection route generation."""

from collections import Counter, defaultdict, deque
from datetime import date
from math import isfinite

from app.core.errors import InvalidIntegration
from app.integrations.optimizacion_recorrido import (
    Coordenada,
    OptimizacionRecorridoIntegracion,
)
from app.modules.logistics import repository
from app.modules.turnos.reglas import FERIADOS


def is_business_day(route_date: date) -> bool:
    return (
        route_date.weekday() < 5
        and route_date not in FERIADOS
    )


def coordinate_key(
    coordinates: Coordenada,
) -> tuple[float, float]:
    latitude = float(coordinates["lat"])
    longitude = float(coordinates["lon"])

    if (
        not isfinite(latitude)
        or not isfinite(longitude)
        or not -90 <= latitude <= 90
        or not -180 <= longitude <= 180
        or (latitude, longitude) == (0, 0)
    ):
        raise ValueError("Invalid laboratory coordinates.")

    return latitude, longitude


def group_samples_by_lab(
    samples: list[dict],
) -> list[dict]:
    laboratories = {}

    for sample in samples:
        appointment = sample["appointments"]
        laboratory = appointment["extraction_labs"]

        lab_id = laboratory["id"]

        if lab_id not in laboratories:
            laboratories[lab_id] = {
                "lab_id": lab_id,
                "address": laboratory["address"],
                "latitude": laboratory["latitude"],
                "longitude": laboratory["longitude"],
                "sample_ids": [],
            }

        laboratories[lab_id]["sample_ids"].append(
            sample["id"]
        )

    return list(laboratories.values())


def laboratory_coordinates(
    laboratory: dict,
) -> Coordenada:
    try:
        latitude, longitude = coordinate_key(
            {
                "lat": laboratory["latitude"],
                "lon": laboratory["longitude"],
            }
        )

    except (
        KeyError,
        TypeError,
        ValueError,
        OverflowError,
    ) as exc:
        raise ValueError(
            f"Invalid coordinates for laboratory "
            f"{laboratory.get('lab_id')}."
        ) from exc

    return {
        "lat": latitude,
        "lon": longitude,
    }


def build_stop(laboratory: dict) -> dict:
    return {
        "lab_id": laboratory["lab_id"],
        "sample_ids": laboratory["sample_ids"],
    }


def order_stops(
    laboratories: list[dict],
    optimizer: OptimizacionRecorridoIntegracion,
) -> list[dict]:
    if not laboratories:
        return []

    coordinates = [
        laboratory_coordinates(laboratory)
        for laboratory in laboratories
    ]

    # MA9 preserves the first and last points.
    # Routes with fewer than three stops cannot be reordered.
    if len(laboratories) <= 2:
        return [
            build_stop(laboratory)
            for laboratory in laboratories
        ]

    original_keys = [
        coordinate_key(point)
        for point in coordinates
    ]

    ordered_coordinates = optimizer.ordenar_recorrido(
        coordinates
    )

    try:
        ordered_keys = [
            coordinate_key(point)
            for point in ordered_coordinates
        ]

        if Counter(original_keys) != Counter(ordered_keys):
            raise ValueError(
                "The optimizer changed the original coordinates."
            )

        if ordered_keys[0] != original_keys[0]:
            raise ValueError(
                "The optimizer changed the starting point."
            )

        if ordered_keys[-1] != original_keys[-1]:
            raise ValueError(
                "The optimizer changed the destination."
            )

    except (
        KeyError,
        TypeError,
        ValueError,
        OverflowError,
    ) as exc:
        raise InvalidIntegration(
            "optimizacion_recorrido"
        ) from exc

    laboratories_by_coordinates = defaultdict(deque)

    for laboratory, key in zip(
        laboratories,
        original_keys,
        strict=True,
    ):
        laboratories_by_coordinates[key].append(
            laboratory
        )

    stops = []

    for key in ordered_keys:
        laboratory = (
            laboratories_by_coordinates[key].popleft()
        )

        stops.append(
            build_stop(laboratory)
        )

    return stops


def generate_daily_route(
    carrier_id: str,
    province: str,
    route_date: date,
    optimizer: OptimizacionRecorridoIntegracion,
) -> int | None:
    # Routes are only generated on business days.
    if not is_business_day(route_date):
        return None

    # An existing route must retain its original order.
    existing_route = repository.get_daily_route(
        carrier_id,
        route_date,
    )

    if existing_route is not None:
        return existing_route["id"]

    # Retrieve eligible samples for the route date.
    samples = repository.get_pending_samples(
        province,
        route_date,
    )

    laboratories = group_samples_by_lab(
        samples
    )

    stops = order_stops(
        laboratories,
        optimizer,
    )

    # Persist the complete route atomically.
    return repository.create_daily_route(
        carrier_id=carrier_id,
        route_date=route_date,
        province=province,
        stops=stops,
    )