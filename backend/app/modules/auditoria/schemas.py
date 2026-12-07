from pydantic import BaseModel


class AuditEntryOut(BaseModel):
    """Una modificación: qué entidad, qué hizo, quién y cuándo."""

    id: int
    entity: str
    entity_id: str
    action: str
    changed_at: str
    changed_by_name: str | None
    details: dict
