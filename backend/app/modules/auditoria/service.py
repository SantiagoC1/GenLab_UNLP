from app.modules.auditoria import repository


def record_audit(
    entity: str, entity_id: str, action: str, user_id: str, details: dict | None = None
) -> None:
    """Anota quién modificó una entidad y qué cambió.

    REUTILIZABLE: los services de los módulos la llaman después de
    guardar el cambio. `details` va resumido, sin datos clínicos.
    """
    repository.insert(
        {
            "entity": entity,
            "entity_id": entity_id,
            "action": action,
            "changed_by": user_id,
            "details": details or {},
        }
    )


def list_entries(entity: str | None) -> list[dict]:
    """Las últimas modificaciones, con el nombre de quien las hizo."""
    return [
        {
            "id": row["id"],
            "entity": row["entity"],
            "entity_id": row["entity_id"],
            "action": row["action"],
            "changed_at": row["changed_at"],
            "changed_by_name": _full_name(row["users"]),
            "details": row["details"],
        }
        for row in repository.list_entries(entity)
    ]


def _full_name(person: dict | None) -> str | None:
    """Nombre y apellido, o None si no hay usuario."""
    if person is None:
        return None
    return f"{person['first_name']} {person['last_name']}"
