import logging
from datetime import date

import httpx
from postgrest.exceptions import APIError

from app.database import supabase_admin
from app.modules.logistics.errors import (
    pickup_persistence_error,
    translate_pickup_error,
)


logger = logging.getLogger(__name__)


def get_daily_route(
    carrier_id: str,
    route_date: date | str,
):
    response = (
        supabase_admin.table("daily_routes")
        .select("id,day,province,arrived_at")
        .eq("carrier_id", carrier_id)
        .eq("day", _date_to_iso(route_date))
        .limit(1)
        .execute()
    )

    return response.data[0] if response.data else None


def get_route_stops(route_id: int):
    response = (
        supabase_admin.table("route_stops")
        .select(
            "lab_id,position,picked_up_at,"
            "extraction_labs("
            "id,name,address,province,latitude,longitude"
            ")"
        )
        .eq("route_id", route_id)
        .order("position")
        .execute()
    )

    return response.data or []


def get_active_carriers() -> list[dict]:
    response = (
        supabase_admin.table("users")
        .select("id,province")
        .eq("role", "transportista")
        .eq("approved", True)
        .eq("blocked", False)
        .not_.is_("province", "null")
        .order("province")
        .execute()
    )

    return [
        carrier
        for carrier in (response.data or [])
        if carrier["province"].strip()
    ]


def get_pending_samples(
    province: str,
    route_date: date,
) -> list[dict]:
    samples = []
    page_size = 500
    offset = 0

    while True:
        response = (
            supabase_admin.rpc(
                "get_pending_samples",
                {
                    "p_province": province,
                    "p_day": route_date.isoformat(),
                },
            )
            .range(
                offset,
                offset + page_size - 1,
            )
            .execute()
        )

        rows = response.data or []
        samples.extend(rows)

        if len(rows) < page_size:
            break

        offset += page_size

    return samples


def get_route_samples(route_id: int):
    response = (
        supabase_admin.table("route_stop_samples")
        .select(
            "lab_id,sample_id,"
            "samples(id,study_id,volume_ml,taken_at)"
        )
        .eq("route_id", route_id)
        .order("sample_id")
        .execute()
    )

    return response.data or []


def create_daily_route(
    carrier_id: str,
    route_date: date,
    province: str,
    stops: list[dict],
) -> int:
    response = supabase_admin.rpc(
        "create_daily_route",
        {
            "p_carrier_id": carrier_id,
            "p_day": route_date.isoformat(),
            "p_province": province,
            "p_stops": stops,
        },
    ).execute()

    return int(response.data)

def register_pickup(
    carrier_id: str,
    route_date: date,
    laboratory_id: int,
) -> dict:
    """Confirm a collection stop through an atomic database operation."""

    try:
        response = supabase_admin.rpc(
            "register_route_pickup",
            {
                "p_carrier_id": carrier_id,
                "p_day": route_date.isoformat(),
                "p_lab_id": laboratory_id,
            },
        ).execute()

    except APIError as error:
        translated_error = translate_pickup_error(error)

        if translated_error.status_code == 500:
            logger.exception("Unexpected pickup database error")

        raise translated_error from error

    except httpx.RequestError as error:
        logger.exception("Pickup database request failed")
        raise pickup_persistence_error() from error

    if not isinstance(response.data, dict):
        logger.error("Invalid pickup database response")
        raise pickup_persistence_error()

    return response.data

def _date_to_iso(value: date | str) -> str:
    if isinstance(value, date):
        return value.isoformat()

    return value