from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.core.enums import Rol
from app.core.security import require_role
from app.core.validation import raise_if_invalid
from app.modules.tablero_bi import service, validate
from app.modules.tablero_bi.schemas import (
    DetailOut,
    Filters,
    FiltersOut,
    GroupedOut,
    LoadOut,
    Metrics,
)

MAX_PAGE_SIZE = 200
DEFAULT_PAGE_SIZE = 50
MAX_PATHOLOGY_ID = 2_147_483_647

router = APIRouter(
    prefix="/tablero-bi",
    tags=["tablero-bi"],
    dependencies=[Depends(require_role(Rol.GERENTE_MEDICO, Rol.ADMINISTRADOR_GENERAL))],
)


def get_filters(
    since: Annotated[date | None, Query(alias="desde")] = None,
    until: Annotated[date | None, Query(alias="hasta")] = None,
    doctor_id: Annotated[UUID | None, Query(alias="medico")] = None,
    pathology_id: Annotated[int | None, Query(alias="patologia", ge=1, le=MAX_PATHOLOGY_ID)] = None,
) -> Filters:
    """Filtros comunes a todos los endpoints, ya validados."""
    filters = Filters(since=since, until=until, doctor_id=doctor_id, pathology_id=pathology_id)
    raise_if_invalid(validate.validate_filters(filters))
    return filters


Selected = Annotated[Filters, Depends(get_filters)]


@router.get("/filtros")
def filter_options() -> FiltersOut:
    """Médicos y patologías para armar los filtros."""
    return service.filter_options()


@router.get("/ultima-carga")
def last_load() -> LoadOut:
    """Fecha de la última carga del warehouse."""
    return service.last_load()


@router.get("/resumen")
def summary(filters: Selected) -> Metrics:
    """Totales de las métricas con los filtros elegidos."""
    return service.summary(filters)


@router.get("/metricas")
def metrics(
    filters: Selected,
    group_by: Annotated[str, Query(alias="agrupar_por")],
) -> GroupedOut:
    """Las métricas cortadas por una dimensión (mes, médico, patología...)."""
    raise_if_invalid(validate.validate_group_by(group_by))
    return service.grouped(filters, group_by)


@router.get("/estudios")
def studies(
    filters: Selected,
    limit: Annotated[int, Query(alias="limite", ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
    offset: Annotated[int, Query(alias="desde_fila", ge=0)] = 0,
) -> DetailOut:
    """Detalle de estudios, una página por vez."""
    return service.study_list(filters, limit, offset)
