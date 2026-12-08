import logging
from datetime import date

import httpx
from postgrest.exceptions import APIError

from app.database import supabase_admin
from app.modules.logistics.errors import (
    pickup_persistence_error,
    translate_pickup_error,
)

from app.modules.logistics.errors import (
    delivery_persistence_error,
    translate_delivery_error,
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

def register_delivery(
    carrier_id: str,
    route_date: date,
) -> dict:
    """Persist route delivery and batch assignments atomically."""
    try:
        response = supabase_admin.rpc(
            "register_route_delivery",
            {
                "p_carrier_id": carrier_id,
                "p_route_date": route_date.isoformat(),
            },
        ).execute()

    except APIError as error:
        raise translate_delivery_error(error) from error

    except httpx.HTTPError as error:
        logger.exception("Route delivery request failed")
        raise delivery_persistence_error() from error

    if not isinstance(response.data, dict):
        logger.error("Invalid route delivery response")
        raise delivery_persistence_error()

    return response.data


def get_batches() -> list[dict]:
    """Retrieve all persisted batches and their integration metadata."""
    batches: list[dict] = []
    page_size = 500
    offset = 0

    while True:
        response = (
            supabase_admin.table("batches")
            .select(
                "id,state,closure_reason,created_at,"
                "closed_at,permit_pdf_path,csv_path,"
                "authorized_at,authorization_error,"
                "authorization_started_at,"
                "fedex_url,pickup_at,fedex_pickup_id,"
                "fedex_request_status,fedex_request_started_at,"
                "fedex_request_error,collected_at"
            )
            .order("id", desc=True)
            .range(offset, offset + page_size - 1)
            .execute()
        )

        rows = response.data or []
        batches.extend(rows)

        if len(rows) < page_size:
            break

        offset += page_size

    return batches


def get_batch(batch_id: int) -> dict | None:
    """Retrieve a persisted batch and its integration metadata."""
    response = (
        supabase_admin.table("batches")
        .select(
            "id,state,closure_reason,created_at,"
            "closed_at,permit_pdf_path,csv_path,"
            "authorized_at,authorization_error,"
            "authorization_started_at,"
            "fedex_url,pickup_at,fedex_pickup_id,"
            "fedex_request_status,fedex_request_started_at,"
            "fedex_request_error,collected_at"
        )
        .eq("id", batch_id)
        .limit(1)
        .execute()
    )

    return response.data[0] if response.data else None


def get_batch_studies(batch_id: int) -> list[dict]:
    """Retrieve studies currently assigned to a batch."""
    studies: list[dict] = []
    page_size = 500
    offset = 0

    while True:
        response = (
            supabase_admin.table("studies")
            .select("id,batch_id,state,pompe_urgent")
            .eq("batch_id", batch_id)
            .order("id")
            .range(offset, offset + page_size - 1)
            .execute()
        )

        rows = response.data or []
        studies.extend(rows)

        if len(rows) < page_size:
            break

        offset += page_size

    return studies

def _execute_fedex_rpc(
    function_name: str,
    parameters: dict,
) -> dict:
    """Execute an atomic FedEx persistence operation."""
    from app.modules.logistics.errors import (
        fedex_persistence_error,
        translate_fedex_error,
    )

    try:
        response = supabase_admin.rpc(
            function_name,
            parameters,
        ).execute()

    except APIError as error:
        translated_error = translate_fedex_error(error)

        if translated_error.status_code == 500:
            logger.exception(
                "Unexpected FedEx database error"
            )

        raise translated_error from error

    except httpx.HTTPError as error:
        logger.exception(
            "FedEx database request failed"
        )
        raise fedex_persistence_error() from error

    if not isinstance(response.data, dict):
        logger.error(
            "Invalid FedEx database response"
        )
        raise fedex_persistence_error()

    return response.data


def begin_fedex_pickup_request(
    batch_id: int,
    pickup_at: str,
) -> dict:
    """Reserve a pickup request before calling FedEx."""
    return _execute_fedex_rpc(
        "begin_fedex_pickup_request",
        {
            "p_batch_id": batch_id,
            "p_pickup_at": pickup_at,
        },
    )


def complete_fedex_pickup_request(
    batch_id: int,
    request_started_at: str,
    pickup_id: str,
    tracking_url: str,
) -> dict:
    """Persist a pickup confirmed by FedEx."""
    return _execute_fedex_rpc(
        "complete_fedex_pickup_request",
        {
            "p_batch_id": batch_id,
            "p_request_started_at": request_started_at,
            "p_pickup_id": pickup_id,
            "p_tracking_url": tracking_url,
        },
    )


def fail_fedex_pickup_request(
    batch_id: int,
    request_started_at: str,
    request_status: str,
    error_message: str,
) -> dict:
    """Persist a rejected or uncertain pickup request."""
    return _execute_fedex_rpc(
        "fail_fedex_pickup_request",
        {
            "p_batch_id": batch_id,
            "p_request_started_at": request_started_at,
            "p_request_status": request_status,
            "p_error": error_message,
        },
    )


def confirm_fedex_collection(
    batch_id: int,
    pickup_id: str,
    changed_by: str | None = None,
) -> dict:
    """Confirm collection and update all assigned studies atomically."""
    return _execute_fedex_rpc(
        "confirm_fedex_collection",
        {
            "p_batch_id": batch_id,
            "p_pickup_id": pickup_id,
            "p_changed_by": changed_by,
        },
    )

LOGISTICS_DOCUMENTS_BUCKET = "logistics-documents"


def get_batch_patients(batch_id: int) -> list[dict]:
    """Retrieve persisted patient information for batch studies."""
    studies = (
        supabase_admin.table("studies")
        .select("id,patient_id")
        .eq("batch_id", batch_id)
        .order("id")
        .execute()
    ).data or []

    patients = []

    for study in studies:
        response = (
            supabase_admin.table("patients")
            .select(
                "dni,first_name,last_name,birth_date"
            )
            .eq("id", study["patient_id"])
            .limit(1)
            .execute()
        )

        if not response.data:
            raise RuntimeError(
                "Patient information not found"
            )

        patient = response.data[0]

        patients.append(
            {
                "study_id": study["id"],
                "dni": patient["dni"],
                "first_name": patient["first_name"],
                "last_name": patient["last_name"],
                "birth_date": patient["birth_date"],
            }
        )

    return patients


def upload_batch_document(
    path: str,
    content: bytes,
    content_type: str,
) -> None:
    """Upload a private logistics document without overwriting it."""
    supabase_admin.storage.from_(
        LOGISTICS_DOCUMENTS_BUCKET
    ).upload(
        path=path,
        file=content,
        file_options={
            "content-type": content_type,
            "upsert": "false",
        },
    )


def download_batch_document(path: str) -> bytes:
    """Download a private logistics document."""
    return supabase_admin.storage.from_(
        LOGISTICS_DOCUMENTS_BUCKET
    ).download(path)


def authorize_batch(
    batch_id: int,
    started_at: str,
    csv_path: str,
    permit_pdf_path: str,
) -> dict:
    """Persist a reserved Ministry authorization atomically."""
    response = supabase_admin.rpc(
        "authorize_batch_atomic",
        {
            "p_batch_id": batch_id,
            "p_started_at": started_at,
            "p_csv_path": csv_path,
            "p_permit_pdf_path": permit_pdf_path,
        },
    ).execute()

    if not isinstance(response.data, dict):
        raise RuntimeError(
            "Invalid batch authorization response"
        )

    return response.data


def record_authorization_error(
    batch_id: int,
    started_at: str,
    message: str,
) -> None:
    """Release a reserved authorization after a technical failure."""
    supabase_admin.rpc(
        "fail_batch_authorization",
        {
            "p_batch_id": batch_id,
            "p_started_at": started_at,
            "p_error": message,
        },
    ).execute()

def begin_batch_authorization(
    batch_id: int,
) -> dict:
    """Reserve a closed batch for Ministry authorization."""
    response = supabase_admin.rpc(
        "begin_batch_authorization",
        {
            "p_batch_id": batch_id,
        },
    ).execute()

    if not isinstance(response.data, dict):
        raise RuntimeError(
            "Invalid batch authorization reservation"
        )

    return response.data

def remove_batch_documents(
    paths: list[str],
) -> None:
    """Remove documents from a failed authorization attempt."""
    if not paths:
        return

    supabase_admin.storage.from_(
        LOGISTICS_DOCUMENTS_BUCKET
    ).remove(paths)