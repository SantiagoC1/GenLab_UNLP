from app.modules.tablero_bi.schemas import Filters
from app.modules.tablero_bi.service import GROUPINGS


def validate_filters(filters: Filters) -> list[str]:
    """Valida que el rango de fechas tenga sentido."""
    errors = []
    if filters.since and filters.until and filters.since > filters.until:
        errors.append("La fecha desde no puede ser posterior a la fecha hasta.")
    return errors


def validate_group_by(group_by: str) -> list[str]:
    """Valida que la dimensión de agrupación sea una de las conocidas."""
    if group_by not in GROUPINGS:
        options = ", ".join(GROUPINGS)
        return [f"No se puede agrupar por '{group_by}'. Opciones: {options}."]
    return []
