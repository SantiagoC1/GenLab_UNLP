"""Lecturas del warehouse (schema `dw`): solo consultas, nunca escribe."""

from app.database import supabase_admin
from app.modules.tablero_bi.schemas import Filters

PAGE_SIZE = 1000

STUDY_COLUMNS = (
    "study_id, request_date, year, quarter, month, year_month, result_date, "
    "patient, sex, age_group, doctor_id, doctor, province, insurer, state, "
    "state_order, study_count, budget_usd, collected_usd, coupon_discount_usd, "
    "gene_count, days_request_to_result, is_pompe_urgent, was_rejected, "
    "had_resampling, pathology_ids, pathology_names"
)


def _dw(name: str):
    """La tabla o vista del schema `dw`, con el cliente de servicio."""
    return supabase_admin.schema("dw").table(name)


def _studies_query(filters: Filters):
    """Consulta de `dw.v_study` con los filtros que vengan informados."""
    query = _dw("v_study").select(STUDY_COLUMNS).order("study_id")
    if filters.since:
        query = query.gte("request_date", filters.since.isoformat())
    if filters.until:
        query = query.lte("request_date", filters.until.isoformat())
    if filters.doctor_id:
        query = query.eq("doctor_id", str(filters.doctor_id))
    if filters.pathology_id is not None:
        query = query.contains("pathology_ids", [filters.pathology_id])
    return query


def list_studies(filters: Filters) -> list[dict]:
    """Todos los estudios que cumplen los filtros, de a páginas.

    PostgREST responde como máximo 1000 filas por pedido: se sigue
    pidiendo hasta que llega una página incompleta.
    """
    rows: list[dict] = []
    start = 0
    while True:
        page = _studies_query(filters).range(start, start + PAGE_SIZE - 1).execute().data
        rows.extend(page)
        if len(page) < PAGE_SIZE:
            return rows
        start += PAGE_SIZE


def list_doctors() -> list[dict]:
    """Médicos que pidieron estudios, para el filtro del tablero."""
    return _dw("dim_doctor").select("user_id, full_name").order("full_name").execute().data


def list_pathologies() -> list[dict]:
    """Patologías cargadas, para el filtro del tablero."""
    return _dw("dim_pathology").select("pathology_id, name").order("name").execute().data


def last_load() -> dict | None:
    """La carga más reciente del warehouse, o None si nunca se cargó."""
    rows = _dw("load_log").select("loaded_at, study_count").order("loaded_at", desc=True).limit(1)
    data = rows.execute().data
    return data[0] if data else None
