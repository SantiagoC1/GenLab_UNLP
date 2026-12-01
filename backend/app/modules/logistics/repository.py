from datetime import date

from app.database import supabase_admin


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


def get_active_carriers():
    response = (
        supabase_admin.table("users")
        .select("id,province")
        .eq("role", "transportista")
        .eq("blocked", False)
        .not_.is_("province", "null")
        .execute()
    )

    return response.data or []


def get_pending_samples(province: str):
    samples = []
    page_size = 500
    offset = 0

    while True:
        response = (
            supabase_admin.table("samples")
            .select(
                "id,study_id,volume_ml,taken_at,appointment_id,"
                "studies!inner(id,state),"
                "appointments!samples_appointment_study_fkey!inner("
                "id,status,lab_id,"
                "extraction_labs!inner("
                "id,name,address,province,latitude,longitude"
                ")"
                ")"
            )
            .eq("studies.state", "ListoParaRetirar")
            .eq("appointments.status", "Realizado")
            .eq(
                "appointments.extraction_labs.province",
                province,
            )
            .order("id")
            .range(offset, offset + page_size - 1)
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

def _date_to_iso(value: date | str) -> str:
    if isinstance(value, date):
        return value.isoformat()

    return value