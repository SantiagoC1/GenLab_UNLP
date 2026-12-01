from collections import defaultdict
from datetime import date

from app.modules.logistics import repository
from app.modules.turnos.reglas import FERIADOS


def is_business_day(route_date: date) -> bool:
    return (
        route_date.weekday() < 5
        and route_date not in FERIADOS
    )


def group_samples_by_lab(samples: list[dict]) -> list[dict]:
    laboratories = {}

    for sample in samples:
        appointment = sample["appointments"]
        laboratory = appointment["extraction_labs"]

        lab_id = laboratory["id"]

        if lab_id not in laboratories:
            laboratories[lab_id] = {
                "lab_id": lab_id,
                "address": laboratory["address"],
                "sample_ids": [],
            }

        laboratories[lab_id]["sample_ids"].append(
            sample["id"]
        )

    return list(laboratories.values())


def order_stops(
    laboratories: list[dict],
    optimizer,
) -> list[dict]:
    if not laboratories:
        return []

    addresses = [
        laboratory["address"]
        for laboratory in laboratories
    ]

    ordered_addresses = optimizer.ordenar_recorrido(
        addresses
    )

    if sorted(ordered_addresses) != sorted(addresses):
        raise ValueError(
            "MA9 devolvió un recorrido inválido."
        )

    laboratories_by_address = defaultdict(list)

    for laboratory in laboratories:
        laboratories_by_address[
            laboratory["address"]
        ].append(laboratory)

    stops = []

    for address in ordered_addresses:
        laboratory = laboratories_by_address[address].pop(0)

        stops.append(
            {
                "lab_id": laboratory["lab_id"],
                "sample_ids": laboratory["sample_ids"],
            }
        )

    return stops


def generate_daily_route(
    carrier_id: str,
    province: str,
    route_date: date,
    optimizer,
) -> int | None:
    # No generar recorridos en días no laborables.
    if not is_business_day(route_date):
        return None

    # Mantener el recorrido original si ya fue generado.
    existing_route = repository.get_daily_route(
        carrier_id,
        route_date,
    )

    if existing_route is not None:
        return existing_route["id"]

    # Consultar las muestras persistidas en Supabase.
    samples = repository.get_pending_samples(province)

    # Agrupar las muestras por laboratorio.
    laboratories = group_samples_by_lab(samples)

    # Obtener el orden mediante MA9.
    stops = order_stops(laboratories, optimizer)

    # Persistir el recorrido completo de manera atómica.
    return repository.create_daily_route(
        carrier_id=carrier_id,
        route_date=route_date,
        province=province,
        stops=stops,
    )


def generate_daily_routes(
    route_date: date,
    optimizer,
) -> dict[str, int | None]:
    if not is_business_day(route_date):
        return {}

    carriers = repository.get_active_carriers()

    generated_routes = {}

    for carrier in carriers:
        carrier_id = str(carrier["id"])

        generated_routes[carrier_id] = generate_daily_route(
            carrier_id=carrier_id,
            province=carrier["province"],
            route_date=route_date,
            optimizer=optimizer,
        )

    return generated_routes