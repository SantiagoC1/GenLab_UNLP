"""Indicadores del tablero de gerencia, calculados desde el warehouse.

La carga (`dw.refresh()`) ya deja resuelto cada número por estudio: acá
solo se suman, se promedian y se agrupan.

Un estudio con más de una patología cuenta una vez en cada una. Por eso,
al agrupar por patología, la suma de los grupos puede dar más que el
total de estudios.
"""

from collections.abc import Callable

from app.modules.tablero_bi import repository
from app.modules.tablero_bi.schemas import (
    DetailOut,
    Filters,
    FiltersOut,
    Group,
    GroupedOut,
    LoadOut,
    Metrics,
    Option,
    StudyDetail,
)

Keys = Callable[[dict], list[tuple[str, str]]]


def _same_value(field: str) -> Keys:
    """Agrupa por el valor de una columna de la vista."""

    def keys(row: dict) -> list[tuple[str, str]]:
        return [(str(row[field]), str(row[field]))]

    return keys


def _by_quarter(row: dict) -> list[tuple[str, str]]:
    """Trimestre con el año, por ejemplo `2026-T4`."""
    label = f"{row['year']}-T{row['quarter']}"
    return [(label, label)]


def _by_doctor(row: dict) -> list[tuple[str, str]]:
    """El médico se identifica por su usuario y se muestra por su nombre."""
    return [(row["doctor_id"], row["doctor"])]


def _by_pathology(row: dict) -> list[tuple[str, str]]:
    """Una clave por cada patología del estudio."""
    ids, names = row["pathology_ids"], row["pathology_names"]
    return [(str(i), name) for i, name in zip(ids, names, strict=True)]


GROUPINGS: dict[str, Keys] = {
    "year": _same_value("year"),
    "quarter": _by_quarter,
    "month": _same_value("year_month"),
    "day": _same_value("request_date"),
    "doctor": _by_doctor,
    "pathology": _by_pathology,
    "insurer": _same_value("insurer"),
    "state": _same_value("state"),
    "province": _same_value("province"),
    "sex": _same_value("sex"),
    "age_group": _same_value("age_group"),
}
TIME_GROUPINGS = ("year", "quarter", "month", "day")


def _money(value: float) -> float:
    """Importe redondeado a dos decimales."""
    return round(float(value), 2)


def _mean(values: list[float]) -> float | None:
    """Promedio con dos decimales, o None si no hay valores."""
    return round(sum(values) / len(values), 2) if values else None


def _rate(count: int, studies: int) -> float | None:
    """Proporción entre 0 y 1, o None si no hay estudios."""
    return round(count / studies, 4) if studies else None


def metrics_of(rows: list[dict]) -> Metrics:
    """Las métricas del tablero para un conjunto de estudios.

    Los días hasta el resultado se promedian solo entre los estudios que
    ya tienen resultado, y los genes solo entre los que tienen presupuesto.
    """
    studies = sum(row["study_count"] for row in rows)
    days = [
        float(row["days_request_to_result"])
        for row in rows
        if row["days_request_to_result"] is not None
    ]
    genes = [row["gene_count"] for row in rows if row["gene_count"] is not None]
    return Metrics(
        studies=studies,
        budget_usd=_money(sum(row["budget_usd"] for row in rows)),
        collected_usd=_money(sum(row["collected_usd"] for row in rows)),
        coupon_discount_usd=_money(sum(row["coupon_discount_usd"] for row in rows)),
        avg_days_to_result=_mean(days),
        rejection_rate=_rate(sum(row["was_rejected"] for row in rows), studies),
        resampling_rate=_rate(sum(row["had_resampling"] for row in rows), studies),
        pompe_urgent=sum(row["is_pompe_urgent"] for row in rows),
        avg_genes=_mean(genes),
    )


def group_rows(rows: list[dict], group_by: str, pathology_id: int | None = None) -> list[Group]:
    """Agrupa los estudios por una dimensión y calcula las métricas de cada grupo.

    Las fechas salen en orden cronológico y los estados en el orden del
    circuito. El resto, del grupo con más estudios al que menos. Si se
    filtró por una patología, al agrupar por patología queda solo esa.
    """
    labels: dict[str, str] = {}
    members: dict[str, list[dict]] = {}
    for row in rows:
        for key, label in GROUPINGS[group_by](row):
            labels[key] = label
            members.setdefault(key, []).append(row)
    if group_by == "pathology" and pathology_id is not None:
        members = {k: v for k, v in members.items() if k == str(pathology_id)}
    groups = [
        Group(key=key, label=labels[key], **metrics_of(group).model_dump())
        for key, group in members.items()
    ]
    state_order = {row["state"]: row["state_order"] for row in rows}
    if group_by in TIME_GROUPINGS:
        groups.sort(key=lambda g: g.key)
    elif group_by == "state":
        groups.sort(key=lambda g: state_order[g.key])
    else:
        groups.sort(key=lambda g: (-g.studies, g.label))
    return groups


def summary(filters: Filters) -> Metrics:
    """Totales de las tarjetas del tablero con los filtros elegidos."""
    return metrics_of(repository.list_studies(filters))


def grouped(filters: Filters, group_by: str) -> GroupedOut:
    """Las métricas cortadas por una dimensión, para los gráficos."""
    rows = repository.list_studies(filters)
    groups = group_rows(rows, group_by, filters.pathology_id)
    return GroupedOut(group_by=group_by, groups=groups)


def study_list(filters: Filters, limit: int, offset: int) -> DetailOut:
    """Una página del detalle de estudios, del más reciente al más antiguo."""
    rows = repository.list_studies(filters)
    rows.sort(key=lambda r: (r["request_date"], r["study_id"]), reverse=True)
    items = [
        StudyDetail(
            study_id=row["study_id"],
            request_date=row["request_date"],
            patient=row["patient"],
            doctor=row["doctor"],
            pathologies=row["pathology_names"],
            insurer=row["insurer"],
            state=row["state"],
            budget_usd=row["budget_usd"],
            collected_usd=row["collected_usd"],
            days_request_to_result=row["days_request_to_result"],
        )
        for row in rows[offset : offset + limit]
    ]
    return DetailOut(total=len(rows), items=items)


def filter_options() -> FiltersOut:
    """Las opciones de los filtros: médicos y patologías."""
    doctors = repository.list_doctors()
    pathologies = repository.list_pathologies()
    return FiltersOut(
        doctors=[Option(id=d["user_id"], name=d["full_name"]) for d in doctors],
        pathologies=[Option(id=str(p["pathology_id"]), name=p["name"]) for p in pathologies],
    )


def last_load() -> LoadOut:
    """Cuándo se cargó el warehouse por última vez y con cuántos estudios.

    Sirve para que el gerente sepa si los números están al día, porque
    el warehouse no se actualiza solo.
    """
    load = repository.last_load()
    if load is None:
        return LoadOut(loaded_at=None, studies=None)
    return LoadOut(loaded_at=load["loaded_at"], studies=load["study_count"])
